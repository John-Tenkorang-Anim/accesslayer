"""Code listings: program code and its printed output, read as text.

A code listing is monospaced text, usually on a shaded or framed panel. Left
to the figure detector, the panel looks like a drawing and the code becomes a
picture of code, which nobody can copy, search, read aloud or run.

Here the listing is rebuilt character by character. In a fixed-width font
every character sits on a column, so a character's position says exactly how
far it is indented and how output columns line up. The text comes out as it
was typed, indentation and blank lines included.

Two kinds are told apart:

* code, which notebooks (Quarto, R Markdown, Jupyter) print with syntax
  colours, and
* output (a printed table, a message), printed in one colour.

The language is guessed from the code's own words (``<-`` and ``library()``
are R, ``def`` and ``import`` are Python); it only decides highlighting and
whether the reader can offer to run it.
"""

from __future__ import annotations

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

import pymupdf

from accesslayer.pipeline.primitives import Line, PageContent, Rect, TextBlock

MAX_BLANK_LINES = 3
LINE_GAP = 1.6
"""Text lines (in multiples of their size) closer than this belong to one listing."""


@dataclass
class _Char:
    ch: str
    x: float
    y: float
    """Baseline origin."""
    size: float
    color: int
    mono: bool
    advance: float = 0.0
    """The glyph's width."""


@dataclass
class CodeRegion:
    rect: Rect
    highlighted: bool
    """Printed in several colours (syntax highlighting): code rather than output."""
    panel: bool
    """Set on a shaded or framed box (its left edge is the listing's margin)."""
    chars: list[_Char] = field(default_factory=list, repr=False)
    text: str = ""
    language: str | None = None
    role: Literal["code", "output"] = "code"
    """Set for the whole document at once (see build.py)."""


def find_code(page: pymupdf.Page, content: PageContent) -> list[CodeRegion]:
    """Find the code listings on a page and take their lines out of the text blocks.

    The regions' text is filled in by ``finish_code`` once every page has been
    read, because indentation is measured against the whole document.
    """
    areas = _listing_areas(content)
    if not areas:
        return []
    chars = _page_chars(page)
    regions: list[CodeRegion] = []
    for area, panel in areas:
        mine = [c for c in chars if area.expand(1).contains_point(c.x, c.y)]
        visible = [c for c in mine if c.mono and not c.ch.isspace()]
        if not visible:
            continue
        colors = {c.color for c in visible}
        regions.append(CodeRegion(rect=area, highlighted=len(colors) >= 2, panel=panel, chars=mine))
    _remove_lines(content, [r.rect for r in regions])
    return regions


def finish_code(regions: list[CodeRegion]) -> None:
    """Rebuild every listing's text, measuring indentation the same way throughout.

    In a notebook every code panel has the same inner margin, so the margin is
    the smallest distance from a panel's edge to its text anywhere in the
    document. Measured panel by panel, a listing continued from the previous
    page (all of it indented) would lose its indentation.
    """
    offsets = [
        min(c.x for c in r.chars if not c.ch.isspace()) - r.rect.x0
        for r in regions
        if r.panel and any(not c.ch.isspace() for c in r.chars)
    ]
    margin = max(0.0, min(offsets)) if offsets else 0.0
    laid_out: list[tuple[CodeRegion, list[tuple[str, str, int]]]] = []
    for region in regions:
        visible = [c for c in region.chars if not c.ch.isspace()] or region.chars
        left = region.rect.x0 + margin if region.panel else min(c.x for c in visible)
        laid_out.append((region, _layout_rows(region.chars, left, justify=region.highlighted)))
    # How wide a line can be before the page wraps it, in characters.
    longest = max((len(t) for r, rows in laid_out if r.highlighted for t, _, _ in rows), default=0)
    for region, rows in laid_out:
        region.text = _join_rows(rows, longest, region.highlighted)
        region.language = guess_language(region.text)
        region.chars = []


# --- Where the listings are -------------------------------------------------------


def _listing_areas(content: PageContent) -> list[tuple[Rect, bool]]:
    """Panels holding monospaced lines, and runs of monospaced blocks outside panels."""
    mono_blocks = [b for b in content.blocks if b.lines and all(ln.mono for ln in b.lines)]
    if not mono_blocks:
        return []
    areas = [
        p for p in content.panels if any(p.contains_point(*b.rect.center) for b in mono_blocks)
    ]
    # Panels drawn as several pieces (one per page half, a frame and a fill) become one.
    areas = _merge_touching(areas)
    panel_count = len(areas)

    loose = [
        b
        for b in mono_blocks
        if not any(a.contains_point(*b.rect.center) for a in areas)
        and not any(img.contains_point(*b.rect.center) for img in content.image_rects)
        and not any(d.contains_point(*b.rect.center) for d in content.drawing_rects)
    ]
    loose.sort(key=lambda b: b.rect.y0)
    groups: list[list[TextBlock]] = []
    for block in loose:
        last = groups[-1][-1] if groups else None
        if (
            last is not None
            and last.rect.horizontal_overlap(block.rect) > 0
            and block.rect.y0 - last.rect.y1 <= LINE_GAP * block.size
        ):
            groups[-1].append(block)
        else:
            groups.append([block])
    for group in groups:
        lines = [ln for b in group for ln in b.lines]
        # A lone monospaced word is a name in the text (a file, a command), not a listing.
        if len(lines) >= 2 or _looks_like_code(lines[0].text):
            rect = group[0].rect
            for b in group[1:]:
                rect = rect.union(b.rect)
            areas.append(rect)
    return [(area, i < panel_count) for i, area in enumerate(areas)]


def _merge_touching(rects: list[Rect]) -> list[Rect]:
    out: list[Rect] = []
    for rect in sorted(rects, key=lambda r: r.y0):
        for i, existing in enumerate(out):
            if existing.expand(0.5).intersection_area(rect) > 0:
                out[i] = existing.union(rect)
                break
        else:
            out.append(rect)
    return out


def _looks_like_code(text: str) -> bool:
    return bool(re.search(r"[=(){}\[\];<>$#]|^\s*(import|from|def|library|SELECT)\b", text))


def _remove_lines(content: PageContent, areas: list[Rect]) -> None:
    """Take the listings' lines out of the page's text, so they are not read twice."""
    if not areas:
        return
    kept: list[TextBlock] = []
    for block in content.blocks:
        lines: list[Line] = [
            ln
            for ln in block.lines
            if not any(a.expand(1).contains_point(*ln.rect.center) for a in areas)
        ]
        if lines:
            block.lines = lines
            kept.append(block)
    content.blocks = kept
    content.panels = [p for p in content.panels if not any(p.overlap_ratio(a) > 0.5 for a in areas)]


# --- Rebuilding the text ----------------------------------------------------------


def _page_chars(page: pymupdf.Page) -> list[_Char]:
    """Every character on the page with its position.

    All fonts, not only monospaced ones: a listing may borrow a glyph ("…",
    "ℹ") from a fallback font.
    """
    from accesslayer.pipeline.extract import is_mono_span

    data = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    out: list[_Char] = []
    for block in data.get("blocks", []):
        for line in block.get("lines", []):
            if abs(line.get("dir", (1, 0))[1]) > 0.1:
                continue
            for span in line.get("spans", []):
                mono = is_mono_span(span)
                for c in span.get("chars", []):
                    x, y = c["origin"]
                    b = c["bbox"]
                    out.append(
                        _Char(
                            c["c"],
                            x,
                            y,
                            span.get("size", 10.0),
                            span.get("color", 0),
                            mono,
                            advance=b[2] - b[0],
                        )
                    )
    return out


Row = tuple[str, str, int]
"""(text, spacing, blank lines before it); spacing is "grid", "stretched" or "squeezed"."""


def _layout_rows(chars: list[_Char], left: float, *, justify: bool) -> list[Row]:
    """Put each character on its row and column."""
    size = statistics.median(c.size for c in chars)
    rows: list[list[_Char]] = []
    for c in sorted(chars, key=lambda c: (c.y, c.x)):
        if rows and abs(rows[-1][0].y - c.y) <= 0.3 * size:
            rows[-1].append(c)
        else:
            rows.append([c])
    width = _char_width(rows, size)
    baselines = [row[0].y for row in rows]
    steps = [b - a for a, b in zip(baselines, baselines[1:], strict=False) if b - a > 0.5 * size]
    # The usual step between lines, so only a real gap counts as a blank line.
    pitch = Counter(round(s, 1) for s in steps).most_common(1)[0][0] if steps else size * 1.2

    out: list[Row] = []
    for i, row in enumerate(rows):
        blank = 0
        if i > 0:
            gap = round((row[0].y - rows[i - 1][0].y) / pitch) - 1
            blank = max(0, min(MAX_BLANK_LINES, gap))
        text, spacing = _row_text(row, left, width, justify=justify)
        out.append((text, spacing, blank))
    while out and not out[0][0].strip():
        out.pop(0)
    return out


def _row_text(
    row: list[_Char], left: float, width: float, *, justify: bool = True
) -> tuple[str, str]:
    """One printed line: characters on their columns.

    Columns are counted from the character before (not from the margin), so a
    wider glyph from a fallback font does not push the rest of the line off
    the grid. A typesetter that justifies lines stretches (or squeezes) the
    spaces of a line that wraps; such a line is off the grid between words,
    and its words are joined with single spaces instead.
    """
    visible = sorted((c for c in row if not c.ch.isspace()), key=lambda c: c.x)
    if not visible:
        return "", "grid"
    # The empty space between neighbours, in characters (0 inside a word).
    spaces = [
        (b.x - a.x - (a.advance or width)) / width
        for a, b in zip(visible, visible[1:], strict=False)
    ]
    gaps = [s for s in spaces if s > 0.4]
    off = [s for s in gaps if abs(s - round(s)) > 0.08]
    first = max(0, round((visible[0].x - left) / width))
    if justify and len(off) >= 2 and len(off) >= 0.5 * len(gaps):
        words = [visible[0].ch]
        for space, c in zip(spaces, visible[1:], strict=True):
            if space > 0.4:
                words.append(c.ch)
            else:
                words[-1] += c.ch
        spacing = "stretched" if statistics.mean(gaps) > 1 else "squeezed"
        return " " * first + " ".join(words), spacing
    cols = [first]
    for space in spaces:
        cols.append(cols[-1] + 1 + max(0, round(space)))
    line = [" "] * (cols[-1] + 1)
    for col, c in zip(cols, visible, strict=True):
        line[col] = c.ch
    return "".join(line).rstrip(), "grid"


_OPENS = ("(", "{", "[", "|>", "+", "<-", "=", "%>%", "->", ":")


def _join_rows(rows: list[Row], longest: int, highlighted: bool) -> str:
    lines: list[str] = []
    previous: Row | None = None
    for row in rows:
        text, spacing, blank = row
        if (
            previous is not None
            and blank == 0
            and lines
            and _wrapped(previous, text, longest, highlighted)
        ):
            # The document wrapped a long line to fit the page: put it back together.
            joiner = "" if lines[-1].endswith(("-", "–")) else " "
            lines[-1] = lines[-1] + joiner + text.strip()
            previous = (lines[-1], "grid", 0)
            continue
        if spacing != "grid":
            text = _reindent(text, lines)
        lines.extend([""] * blank)
        lines.append(text)
        previous = row
    return "\n".join(lines).rstrip()


def _reindent(text: str, lines: list[str]) -> str:
    """A justified line's leading space was stretched too: indent it like its neighbour."""
    before = next((ln for ln in reversed(lines) if ln.strip()), None)
    if before is None:
        return text
    indent = len(before) - len(before.lstrip())
    if before.rstrip().endswith(_OPENS):
        indent += 2
    return " " * indent + text.strip()


def _wrapped(previous: Row, text: str, longest: int, highlighted: bool) -> bool:
    """Was ``text`` the rest of the line before it, wrapped by the typesetter?

    * A line whose spaces were stretched was broken there: yes.
    * A line whose spaces were squeezed either just fitted, or was broken and
      then tightened; it was broken when it is indented and the next line
      starts at the margin, which code indented like that never does.
    * The same holds for an unjustified line that runs to the right edge, in
      highlighted code. Printed output is left alone: its columns often fill
      the width.
    """
    prev_text, spacing, _ = previous
    if not text.strip() or not prev_text.strip():
        return False
    if spacing == "stretched":
        return True
    indent = len(prev_text) - len(prev_text.lstrip())
    at_margin = indent > 0 and not text.startswith(" ")
    if spacing == "squeezed":
        return at_margin
    return highlighted and at_margin and len(prev_text) >= longest - 3


def _char_width(rows: list[list[_Char]], size: float) -> float:
    """The advance of one character: the usual step between neighbours on a row."""
    steps: list[float] = []
    for row in rows:
        xs = sorted(c.x for c in row)
        steps += [b - a for a, b in zip(xs, xs[1:], strict=False) if 0.2 * size < b - a < size]
    return statistics.median(steps) if steps else 0.6 * size


# --- Language -----------------------------------------------------------------------

_SIGNS: dict[str, list[str]] = {
    "r": [
        r"<-",
        r"\|>",
        r"%>%",
        r"\blibrary\(",
        r"\bfunction\s*\(",
        r"\bc\(",
        r"\bggplot\(",
        r"\$\w",
        r"\bNULL\b",
        r"\bTRUE\b|\bFALSE\b",
    ],
    "python": [
        r"^\s*def \w+\(",
        r"^\s*(import|from) \w+",
        r"\bprint\(",
        r"\bself\.",
        r"^\s*elif\b",
        r":\s*$",
        r"\bNone\b",
        r"\bTrue\b|\bFalse\b",
    ],
    "javascript": [
        r"\b(const|let|var) \w+\s*=",
        r"=>",
        r"\bconsole\.log\(",
        r"\bfunction \w+\(",
        r";\s*$",
        r"\bundefined\b|\bnull\b",
    ],
    "sql": [r"\bSELECT\b", r"\bFROM\b", r"\bWHERE\b", r"\bJOIN\b", r"\bGROUP BY\b"],
    "bash": [r"^\s*\$ ", r"^\s*(pip|npm|cd|ls|git|sudo|apt|brew|echo|export) "],
    "java": [r"\bpublic (static |final )?(class|void|int|String)\b", r"System\.out\."],
    "c": [r"^\s*#include\b", r"\bprintf\(", r"\bint main\("],
    "go": [r"^\s*package \w+", r"\bfunc \w+\(", r":="],
}


def signs_of(text: str, language: str) -> int:
    """How many of a language's telltale signs the text shows."""
    return sum(1 for sign in _SIGNS.get(language, []) if re.search(sign, text, re.M))


def guess_language(text: str) -> str | None:
    scores: Counter[str] = Counter()
    for language, signs in _SIGNS.items():
        for sign in signs:
            hits = len(re.findall(sign, text, re.M))
            if hits:
                scores[language] += min(hits, 5)
    if not scores:
        return None
    (best, score), *rest = scores.most_common()
    if score < 2 or (rest and rest[0][1] == score):
        return None
    return best


def code_role(
    region: CodeRegion, any_highlighted: bool, main_language: str | None = None
) -> Literal["code", "output"]:
    """Printed output: R/Jupyter prompts, or one colour where the document colours its code.

    A short piece in one colour can still be code (a listing's last lines
    carried to the next page); it is kept as code when it reads as a program.
    """
    lines = [ln for ln in region.text.splitlines() if ln.strip()]
    if lines and all(ln.startswith(("## ", "#> ", "Out[")) for ln in lines):
        return "output"
    if any_highlighted and not region.highlighted:
        reads_as_code = region.language is not None or (
            main_language is not None and signs_of(region.text, main_language) > 0
        )
        if not reads_as_code:
            return "output"
    return "code"
