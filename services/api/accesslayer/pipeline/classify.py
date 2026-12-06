"""Stage 4: decide what each text block *is*.

Rules use typography (font size relative to body text, weight), position and
wording. They are deliberately simple and readable: every decision can be
explained to a user ("this was marked as a heading because it is larger than
the body text and numbered 2.1"), and each rule becomes an evaluation category.

Order matters: captions are checked before headings ("Table 1: Results" is
bold and short but is not a section heading), and headings before lists
("1. Introduction" looks like a list item).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Literal

from accesslayer.pipeline.display_math import prose_words as _prose_words
from accesslayer.pipeline.math_speech import math_density
from accesslayer.pipeline.primitives import PageContent, TextBlock, join_lines

BlockKind = Literal[
    "heading", "caption", "list", "footnote", "equation", "equation_number", "paragraph", "entry"
]

KNOWN_SECTIONS = re.compile(
    r"^(abstract|introduction|related work|background|preliminaries|method(s|ology)?|approach|"
    r"experiments?|evaluation|results?|discussion|limitations|conclusions?|future work|"
    r"references|bibliography|acknowledge?ments?|appendix|appendices|supplementary materials?)"
    r"( and [a-z ]+)?$",
    re.I,
)
_NUMBERED_HEADING = re.compile(r"^(?P<num>(\d+(\.\d+)*|[IVX]+|[A-Z])\.?)\s+(?P<title>[A-Z].*)$")
_CAPTION = re.compile(
    r"^(?P<kind>fig(?:ure)?|table|tab)\.?\s*(?P<num>\d+[a-z]?|[IVX]+)(\s*[:.|—–-]\s*|\s*$)", re.I
)
_BULLET = re.compile(r"^\s*(?P<marker>[•◦▪‣∙·●○■□➢►–—*-])\s+")
_ENUM = re.compile(r"^\s*(?P<marker>\(?(\d{1,2}|[a-z]|[ivx]{1,4})[.)])\s+")
_EQ_NUMBER = re.compile(r"\s*\((?P<num>\d+(\.\d+)?[a-z]?)\)\s*$")
_FOOTNOTE_MARKER = re.compile(r"^(?P<marker>\d{1,2}|[*†‡§¶]+)\s*(?=\S)")
_RELATION = re.compile(r"[=≠≈≡≤≥∝<>∈]")


@dataclass
class DocStats:
    body_size: float
    body_font: str = ""

    def is_distinct(self, block: TextBlock) -> bool:
        """Set apart from body text: bold, another typeface, or another size."""
        return (
            block.bold
            or (bool(self.body_font) and block.font != self.body_font)
            or abs(block.size - self.body_size) >= 0.5
        )


@dataclass
class Classified:
    kind: BlockKind
    block: TextBlock
    text: str
    confidence: float = 1.0
    number: str | None = None
    heading_depth: int | None = None
    """Depth implied by numbering: "2" -> 1, "2.1" -> 2. None when unnumbered."""
    caption_kind: Literal["figure", "table"] | None = None
    ordered: bool = False
    items: list[str] = field(default_factory=list)
    marker: str | None = None
    distinct: bool = False
    """Typeset unlike body text (see DocStats.is_distinct)."""
    entry_details: str | None = None
    """For an entry: the rest of its first line and its line of details."""


def is_caption_text(text: str) -> bool:
    return _CAPTION.match(text) is not None


def body_font_size(pages: list[PageContent]) -> float:
    """The font size that covers the most characters: the body text size.

    Code is left out: in a programming assignment it can outweigh the prose,
    and every sentence would then look "larger than body text".
    """
    weights: Counter[float] = Counter()
    for page in pages:
        for block in page.blocks:
            for line in block.lines:
                if not line.mono:
                    weights[round(line.size * 2) / 2] += line.chars
    return weights.most_common(1)[0][0] if weights else 10.0


def body_font_name(pages: list[PageContent]) -> str:
    """The font that covers the most characters: the body typeface (code left out)."""
    weights: Counter[str] = Counter()
    for page in pages:
        for block in page.blocks:
            for line in block.lines:
                if not line.mono:
                    weights[line.font] += line.chars
    return weights.most_common(1)[0][0] if weights else ""


def classify(block: TextBlock, page: PageContent, stats: DocStats) -> Classified:
    text = block.text
    for check in (_caption, _equation_number, _heading, _footnote, _equation, _list):
        result = check(block, text, page, stats)
        if result is not None:
            return result
    return Classified("paragraph", block, text)


# --- Individual rules -----------------------------------------------------------


def _caption(block, text, page, stats) -> Classified | None:
    match = _CAPTION.match(text)
    if not match:
        return None
    kind = "table" if match["kind"].lower().startswith("tab") else "figure"
    return Classified(
        "caption", block, text, confidence=0.9, number=match["num"], caption_kind=kind
    )


def _equation_number(block, text, page, stats) -> Classified | None:
    match = re.fullmatch(r"\((?P<num>\d+(\.\d+)?[a-z]?)\)", text.strip())
    return Classified("equation_number", block, text, number=match["num"]) if match else None


def _heading(block: TextBlock, text: str, page, stats: DocStats) -> Classified | None:
    if len(block.lines) > 3 or block.word_count > 18 or not re.search(r"[A-Za-z]{2}", text):
        return None
    if text.endswith((",", ";")) or (text.endswith(".") and block.word_count > 6):
        return None
    if text.count(",") >= 2:
        return None  # a list of names or places (an author line), not a heading
    if re.match(r"^\d{1,3}:\s", text) or re.match(r"^\d{1,2}\)\s", text):
        return None  # a numbered algorithm step ("6: Step 1") or list item ("3) HEFT.")
    if re.search(r"\[\d{1,3}\]", text):
        return None  # cites a reference: a run-in label in a sentence, not a heading

    numbered = _NUMBERED_HEADING.match(text)
    title_part = numbered["title"] if numbered else text
    larger = block.size >= stats.body_size * 1.12
    bold = block.bold
    caps = title_part.isupper() and len(title_part) > 3 and block.word_count <= 8
    known = KNOWN_SECTIONS.match(title_part.rstrip(".:")) is not None

    if larger:
        confidence = 0.85
    elif bold and (numbered or known or block.word_count <= 10):
        confidence = 0.7
    elif (caps or known) and len(block.lines) == 1:
        confidence = 0.6
    else:
        return None

    depth = None
    number = None
    if numbered:
        number = numbered["num"].rstrip(".")
        depth = number.count(".") + 1 if number[0].isdigit() else 1
        text = numbered["title"].strip()
        confidence = round(min(0.95, confidence + 0.1), 2)
    return Classified(
        "heading",
        block,
        text.rstrip(":."),
        confidence=confidence,
        number=number,
        heading_depth=depth,
    )


def _footnote(block: TextBlock, text: str, page: PageContent, stats: DocStats) -> Classified | None:
    if block.rect.y0 < page.height * 0.8 or block.size > stats.body_size * 0.92:
        return None
    match = _FOOTNOTE_MARKER.match(text)
    if match:
        return Classified(
            "footnote", block, text[match.end() :].strip(), confidence=0.7, marker=match["marker"]
        )
    if block.size <= stats.body_size * 0.85:
        return Classified("footnote", block, text, confidence=0.6)
    return None


def _equation(block: TextBlock, text: str, page, stats) -> Classified | None:
    if len(block.lines) > 4 or len(text) > 300:
        return None
    number = None
    match = _EQ_NUMBER.search(text)
    if match:
        number = match["num"]
        text = text[: match.start()].strip()
    if sum(len(_prose_words(line)) for line in block.lines) >= 3:
        return None  # a sentence with some math in it: a paragraph
    if re.match(r"(where|with|and|such that|for|then|so|since|i\.e\.)\s", text) and not number:
        return None  # "where N = ...": the rest of a sentence, set in the text
    long_words = sum(1 for w in re.findall(r"[A-Za-z]{4,}", text))
    looks_like_math = block.math_font_ratio >= 0.35 or (
        math_density(text) >= 0.12 and _RELATION.search(text) is not None
    )
    if not looks_like_math or long_words > 5 or text.endswith("."):
        return None
    if re.fullmatch(r"\(.*\)", text.strip()) and block.math_font_ratio < 0.35:
        return None  # "(q = 0.4)": an aside in parentheses, read as part of the text
    if len(text.split()) <= 4 and block.math_font_ratio < 0.35 and len(block.lines) == 1:
        # "x = 3" set on its own line in a plain font is usually a short statement
        # in running text, not displayed mathematics.
        return None
    # Text-layer math loses layout (fractions, sub/superscripts): be honest about it.
    return Classified("equation", block, text, confidence=0.45, number=number)


def _list(block: TextBlock, text: str, page, stats) -> Classified | None:
    """Recognise bulleted and enumerated lists.

    Each PDF block may hold a whole list or a single item; consecutive list
    blocks are merged into one list later (see build.py).
    """
    items: list[list[str]] = []
    ordered = False
    for line in block.lines:
        bullet = _BULLET.match(line.text)
        enum = None if bullet else _ENUM.match(line.text)
        if bullet:
            # Bullets carry no meaning, so drop them.
            items.append([line.text[bullet.end() :]])
        elif enum:
            # Keep "(a)" / "1." markers: they are referred to in the text.
            items.append([line.text])
            ordered = True
        elif items:
            items[-1].append(line.text)  # continuation of the current item
        else:
            return None  # text before the first marker: not a list

    confidence = 0.8 if len(items) >= 2 or not ordered else 0.6
    return Classified(
        "list",
        block,
        text,
        confidence=confidence,
        ordered=ordered,
        items=[join_lines(item) for item in items],
    )
