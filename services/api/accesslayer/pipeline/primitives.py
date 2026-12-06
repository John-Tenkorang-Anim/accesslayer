"""Small geometry and text primitives shared by every pipeline stage.

These are deliberately independent of PyMuPDF so the layout algorithms
(reading order, classification) can be unit-tested with hand-made inputs.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from accesslayer.ir.schema import BBox, SourceRef


@dataclass(frozen=True)
class Rect:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return max(0.0, self.x1 - self.x0)

    @property
    def height(self) -> float:
        return max(0.0, self.y1 - self.y0)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    def union(self, other: Rect) -> Rect:
        return Rect(
            min(self.x0, other.x0),
            min(self.y0, other.y0),
            max(self.x1, other.x1),
            max(self.y1, other.y1),
        )

    def intersection_area(self, other: Rect) -> float:
        w = min(self.x1, other.x1) - max(self.x0, other.x0)
        h = min(self.y1, other.y1) - max(self.y0, other.y0)
        return w * h if w > 0 and h > 0 else 0.0

    def overlap_ratio(self, other: Rect) -> float:
        """Fraction of *this* rectangle covered by ``other``."""
        return self.intersection_area(other) / self.area if self.area else 0.0

    def expand(self, margin: float) -> Rect:
        return Rect(self.x0 - margin, self.y0 - margin, self.x1 + margin, self.y1 + margin)

    def contains_point(self, x: float, y: float) -> bool:
        return self.x0 <= x <= self.x1 and self.y0 <= y <= self.y1

    def horizontal_overlap(self, other: Rect) -> float:
        return max(0.0, min(self.x1, other.x1) - max(self.x0, other.x0))

    def vertical_gap(self, other: Rect) -> float:
        """Distance between the rectangles along y (0 if they overlap vertically)."""
        if other.y0 >= self.y1:
            return other.y0 - self.y1
        if self.y0 >= other.y1:
            return self.y0 - other.y1
        return 0.0

    def to_source(self, page: int) -> SourceRef:
        return SourceRef(
            page=page,
            bbox=BBox(
                x0=round(self.x0, 2),
                y0=round(self.y0, 2),
                x1=round(self.x1, 2),
                y1=round(self.y1, 2),
            ),
        )

    @classmethod
    def from_any(cls, r) -> Rect:
        """Build from a PyMuPDF Rect or any 4-sequence."""
        x0, y0, x1, y1 = (float(v) for v in tuple(r)[:4])
        return cls(x0, y0, x1, y1)


@dataclass
class Line:
    text: str
    rect: Rect
    size: float
    bold: bool
    chars: int
    math_font_chars: int = 0
    italic: bool = False
    rotated: bool = False
    font: str = ""
    """Name of the font covering most characters (used to tell typefaces apart)."""
    font_chars: dict[str, int] = field(default_factory=dict)
    """Characters per font, to tell display math from text."""
    runs: list[tuple[str, str | None]] = field(default_factory=list)
    """The text split into runs styled "sub", "sup", "var" or None (empty: all plain)."""
    mono: bool = False
    """Set in a monospaced (typewriter) font: program code, terminal output."""
    lead_bold: str = ""
    """Bold text the line starts with ("PharmaBoard", "Languages:"), if any."""


TextOrigin = Literal["text_layer", "ocr"]


@dataclass
class TextBlock:
    """A run of lines that belong together visually (usually a paragraph)."""

    page: int
    lines: list[Line]
    origin: TextOrigin = "text_layer"

    @property
    def rect(self) -> Rect:
        rect = self.lines[0].rect
        for line in self.lines[1:]:
            rect = rect.union(line.rect)
        return rect

    @property
    def text(self) -> str:
        return join_lines([line.text for line in self.lines])

    @property
    def chars(self) -> int:
        return sum(line.chars for line in self.lines)

    @property
    def size(self) -> float:
        """Font size that covers the most characters in the block."""
        weights: dict[float, int] = {}
        for line in self.lines:
            key = round(line.size * 2) / 2
            weights[key] = weights.get(key, 0) + line.chars
        return max(weights, key=lambda k: weights[k]) if weights else 0.0

    @property
    def bold(self) -> bool:
        bold_chars = sum(line.chars for line in self.lines if line.bold)
        return self.chars > 0 and bold_chars / self.chars > 0.6

    @property
    def font(self) -> str:
        weights: dict[str, int] = {}
        for line in self.lines:
            weights[line.font] = weights.get(line.font, 0) + line.chars
        return max(weights, key=lambda k: weights[k]) if weights else ""

    @property
    def rotated(self) -> bool:
        return all(line.rotated for line in self.lines)

    @property
    def math_font_ratio(self) -> float:
        return sum(line.math_font_chars for line in self.lines) / self.chars if self.chars else 0.0

    @property
    def word_count(self) -> int:
        return len(self.text.split())


@dataclass
class PageContent:
    """Everything extracted from one page, before semantic classification."""

    number: int
    width: float
    height: float
    blocks: list[TextBlock] = field(default_factory=list)
    image_rects: list[Rect] = field(default_factory=list)
    drawing_rects: list[Rect] = field(default_factory=list)
    panels: list[Rect] = field(default_factory=list)
    """Shaded boxes behind monospaced text: the background of a code listing."""
    needs_ocr: bool = False
    ocr_unavailable: bool = False
    cover_sheet: bool = False
    """A publisher's download/terms page; its text is left out of the reader."""

    @property
    def rect(self) -> Rect:
        return Rect(0, 0, self.width, self.height)


# --- Text helpers -------------------------------------------------------------

_WS = re.compile(r"\s+")
_HYPHEN_END = re.compile(r"[A-Za-z]-$")


def normalize_space(text: str) -> str:
    return _WS.sub(" ", text).strip()


def join_marked(lines: list[Line]) -> tuple[str, list[tuple[int, int, str]]]:
    """Like ``join_lines`` on the lines' text, also returning styled character ranges.

    Ranges are (start, end, style) offsets into the joined text: subscripts,
    superscripts and math variables, so the reader can typeset "x_i^2" in a
    sentence instead of "xi2".
    """
    chars: list[tuple[str, str | None]] = []
    for line in lines:
        runs = line.runs or [(line.text, None)]
        flat = [(ch, style) for text, style in runs for ch in text]
        # normalize_space, keeping styles: collapse whitespace, trim the ends.
        squeezed: list[tuple[str, str | None]] = []
        for ch, style in flat:
            if ch.isspace():
                if squeezed and squeezed[-1][0] != " ":
                    squeezed.append((" ", None))
            else:
                squeezed.append((ch, style))
        while squeezed and squeezed[-1][0] == " ":
            squeezed.pop()
        if not squeezed:
            continue
        if not chars:
            chars = squeezed
            continue
        current = "".join(ch for ch, _ in chars)
        if _HYPHEN_END.search(current):
            if squeezed[0][0].islower():
                chars.pop()
            chars.extend(squeezed)
        else:
            chars.append((" ", None))
            chars.extend(squeezed)

    text = "".join(ch for ch, _ in chars)
    marks: list[tuple[int, int, str]] = []
    start = 0
    for i in range(1, len(chars) + 1):
        if i == len(chars) or chars[i][1] != chars[start][1]:
            style = chars[start][1]
            if style:
                marks.append((start, i, style))
            start = i
    return text, marks


def join_lines(lines: list[str]) -> str:
    """Join visual lines into running text, undoing end-of-line hyphenation.

    "distrib-" + "uted training" -> "distributed training", but
    "GPU-" + "Based" -> "GPU-Based": the hyphen is kept (no space) when the next
    line starts with an uppercase letter or digit. A lowercase continuation is
    treated as a split word, by far the common case in academic text.
    """
    out = ""
    for raw in lines:
        line = normalize_space(raw)
        if not line:
            continue
        if not out:
            out = line
        elif _HYPHEN_END.search(out):
            # "distrib-" + "uted" -> "distributed"; "GPU-" + "Based" -> "GPU-Based"
            out = (out[:-1] if line[0].islower() else out) + line
        else:
            out = f"{out} {line}"
    return out
