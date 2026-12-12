"""Display equations, rebuilt from where their glyphs sit on the page.

A PDF stores no equation structure: only glyphs at positions, plus a few
lines (fraction bars). Read in text order, an equation like

    D_ij = ω_0 + Σ_{k ∈ ancestors(i)} δ_k + δ_i      (1)

comes out as scattered pieces ("Dij = ω0 +", "�", "k∈ancestors(i)", ...).
This module puts the structure back, using the same cues a reader's eye does:

* **Baselines and sizes.** A smaller glyph raised above the baseline is a
  superscript; lowered, a subscript.
* **Fraction bars.** A short horizontal rule with glyphs above and below.
* **Limits.** Small rows directly under or over a big operator (Σ, Π, ∫) or
  over/under "max", "min", "lim".
* **Big delimiters.** TeX draws tall brackets from pieces (top, extender,
  bottom); the pieces are joined into one stretchy bracket.
* **Equation numbers.** "(12)" at the right, far from the expression.

The result is a small math tree, written out as MathML (rendered natively by
browsers and read by screen readers), LaTeX (to copy), plain text, and a
spoken form. Nothing is guessed by a model, and nothing is a picture.

Large operators in TeX fonts often have no Unicode mapping in the PDF; their
glyph names ("summationdisplay") are read from the embedded font instead.
"""

from __future__ import annotations

import html
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field

import pymupdf

from accesslayer.pipeline.math_speech import SYMBOLS
from accesslayer.pipeline.primitives import Line, PageContent, Rect, TextBlock

# --- Fonts -------------------------------------------------------------------------

# Fonts that only ever hold math.
MATH_FONT = re.compile(
    r"(CMMI|CMSY|CMEX|CMBSY|CMMIB|MSAM|MSBM|EUFM|EUSM|RSFS|ESINT|STIX.*Math|LMMath|"
    r"Math|Symbol|txmi|txsy|txex|pxmi|pxsy|NewCM.*Math|TeXGyre.*Math)",
    re.I,
)
_TEX_TEXT_FONT = re.compile(r"^(CMR|CMBX|CMTI|CMSL|CMSS|CMTT|CMCSC|SFRM|SFBX|SFTI|LMRoman)", re.I)
_ITALIC_FONT = re.compile(r"(CMMI|Italic|Oblique|-It\b|ItalicMT|CMTI)", re.I)


def font_family(font: str) -> str:
    """'NJQHLE+CMR10' -> 'CMR'; 'NimbusRomNo9L-Regu' -> 'NimbusRomNo9L'."""
    name = font.split("+", 1)[-1]
    if _TEX_TEXT_FONT.match(name):
        return "TEX-TEXT"
    name = re.split(r"[-,]", name, maxsplit=1)[0]
    return re.sub(r"\d+$", "", name)


# --- Glyph names (TeX extension font) ----------------------------------------------

# name -> (character, role, height above baseline, depth below baseline) in em.
_BIG_OPERATORS = {
    "summation": "∑",
    "product": "∏",
    "coproduct": "∐",
    "integral": "∫",
    "contintegral": "∮",
    "union": "⋃",
    "intersection": "⋂",
    "unionmulti": "⨄",
    "logicaland": "⋀",
    "logicalor": "⋁",
    "circleplus": "⨁",
    "circlemultiply": "⨂",
    "circledot": "⨀",
}
_FENCES = {
    "paren": "()",
    "bracket": "[]",
    "brace": "{}",
    "angbracket": "⟨⟩",
    "floor": "⌊⌋",
    "ceiling": "⌈⌉",
}
_FENCE_NAME = re.compile(
    r"^(paren|bracket|brace|angbracket|floor|ceiling)(left|right)?(big|Big|bigg|Bigg|tp|bt|ex|mid)?$"
)
_FENCE_DEPTH = {
    "big": 1.16,
    "Big": 1.76,
    "bigg": 2.36,
    "Bigg": 2.96,
    "tp": 1.8,
    "bt": 1.8,
    "mid": 1.8,
    "ex": 0.6,
    None: 1.2,
}

# Pieces of tall brackets in the Adobe Symbol font (Word, older PDFs).
_SYMBOL_PIECES = {
    0xF8EB: "parenlefttp",
    0xF8EC: "parenleftex",
    0xF8ED: "parenleftbt",
    0xF8F6: "parenrighttp",
    0xF8F7: "parenrightex",
    0xF8F8: "parenrightbt",
    0xF8EE: "bracketlefttp",
    0xF8EF: "bracketleftex",
    0xF8F0: "bracketleftbt",
    0xF8F9: "bracketrighttp",
    0xF8FA: "bracketrightex",
    0xF8FB: "bracketrightbt",
    0xF8F1: "bracelefttp",
    0xF8F2: "braceleftmid",
    0xF8F3: "braceleftbt",
    0xF8F4: "braceex",
    0xF8FC: "bracerighttp",
    0xF8FD: "bracerightmid",
    0xF8FE: "bracerightbt",
}

FUNCTION_NAMES = {
    "log",
    "ln",
    "exp",
    "max",
    "min",
    "sup",
    "inf",
    "lim",
    "liminf",
    "limsup",
    "arg",
    "argmax",
    "argmin",
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "sinh",
    "cosh",
    "tanh",
    "det",
    "dim",
    "ker",
    "deg",
    "gcd",
    "Pr",
    "mod",
    "var",
    "Var",
    "Cov",
    "tr",
    "diag",
    "rank",
    "sgn",
}
_LIMIT_WORDS = {"max", "min", "sup", "inf", "lim", "argmax", "argmin", "liminf", "limsup"}


class FontNames:
    """Glyph names from fonts embedded in the PDF, for glyphs with no Unicode."""

    def __init__(self) -> None:
        self._fonts: dict[int, pymupdf.Font | None] = {}

    def lookup(self, page: pymupdf.Page, font: str, gid: int) -> str | None:
        xref = next((f[0] for f in page.get_fonts() if f[3].split("+", 1)[-1] == font), None)
        if xref is None:
            return None
        if xref not in self._fonts:
            try:
                buffer = page.parent.extract_font(xref)[3]
                self._fonts[xref] = pymupdf.Font(fontbuffer=buffer) if buffer else None
            except Exception:  # unreadable font program
                self._fonts[xref] = None
        loaded = self._fonts[xref]
        if loaded is None:
            return None
        try:
            return pymupdf.mupdf.fz_get_glyph_name2(loaded.this, gid)
        except Exception:
            return None


# --- The math tree -----------------------------------------------------------------


@dataclass
class Tok:
    kind: str  # "mi" | "mn" | "mo" | "mtext"
    text: str
    large: bool = False
    """A big operator (Σ) or a stretchy bracket."""


@dataclass
class Row:
    items: list = field(default_factory=list)


@dataclass
class Frac:
    num: Row
    den: Row


@dataclass
class Accent:
    base: object
    mark: str  # "˜", "ˆ", "¯", "˙", "¨", "ˇ", "˘", "→"


@dataclass
class Cases:
    rows: list[list[Row]]


@dataclass
class Sqrt:
    body: Row


@dataclass
class Scripts:
    base: object
    sub: Row | None = None
    sup: Row | None = None


@dataclass
class Limits:
    base: object
    under: Row | None = None
    over: Row | None = None


@dataclass
class System:
    """Rows aligned on one column, as in an optimisation problem.

    Each row is (label, content, number): the label ("max" with its
    variables, "s.t.") sits right-aligned before the column, the content
    left-aligned after it, and the row's own equation number (if any) at the
    right. An indented continuation row starts with a quad.
    """

    rows: list[tuple[Row | None, Row, str | None]]


@dataclass
class Item:
    """Something placed on the page while parsing: a glyph or a built piece."""

    node: object
    rect: Rect
    base: float | None
    """Baseline, or None for things hung from their own box (big Σ, tall brackets)."""
    size: float
    role: str = "sym"
    text: str = ""
    font: str = ""

    @property
    def cx(self) -> float:
        return (self.rect.x0 + self.rect.x1) / 2

    @property
    def cy(self) -> float:
        return (self.rect.y0 + self.rect.y1) / 2


@dataclass
class DisplayMath:
    """One rebuilt display equation."""

    rect: Rect
    mathml: str
    latex: str
    text: str
    spoken: str
    number: str | None = None
    lines: list[Line] = field(default_factory=list)
    row_numbers: list[str | None] = field(default_factory=list)
    """For a system whose rows are numbered one by one: each row's number."""


# --- Finding display equations on a page ---------------------------------------------

# "(12)", "(12a)", "(4.1)", "(A.3)": equation numbers in any common style.
_EQ_NUM = r"\((?:[A-Z]\.)?\d{1,3}(?:\.\d{1,3})?[a-z]?\)"
_NUMBER_ONLY = re.compile(r"^" + _EQ_NUM + r"$")
_MATH_SYMBOLS = set("=≠≈≡<>≤≥∝∼→←↔⇒⇔∈∉∋⊂⊃⊆⊇∪∩∀∃+−±∓×·÷√∑∏∫∂∇∞≜≔∧∨¬⊕⊗|‖")


def find_display_math(
    page: pymupdf.Page,
    content: PageContent,
    body_font: str,
    body_size: float,
    exclude: list[Rect],
    names: FontNames | None = None,
) -> list[DisplayMath]:
    """Find display equations, rebuild them, and take their lines out of ``content``."""
    body_family = font_family(body_font)
    lines = [
        (block, line)
        for block in content.blocks
        for line in block.lines
        if not any(line.rect.overlap_ratio(r) > 0.5 for r in exclude)
    ]
    names = names or FontNames()
    trace = page.get_texttrace()
    # Rows beside a big left brace are cases, whatever words they hold.
    # The line just left of the brace ("x =") belongs with them. Only the
    # characters a brace can be made of are read here; every glyph is read
    # only if the page turns out to hold math (most pages do not).
    braces = _page_glyphs(page, names, body_family, trace, keep=_may_be_brace)
    cases: set[int] = set()
    for brace in _brace_spans(braces, body_size):
        for _, line in lines:
            middle_y = (line.rect.y0 + line.rect.y1) / 2
            if _NUMBER_ONLY.match(line.text.strip()) or not brace.y0 <= middle_y <= brace.y1:
                continue
            right_of = brace.x1 - 1 <= line.rect.x0 <= brace.x1 + 4 * body_size
            left_of = 0 <= brace.x0 - line.rect.x1 <= 1.5 * body_size
            if right_of or left_of:
                cases.add(id(line))
    edges = _left_edges(lines)
    right_edges = _left_edges(lines, side="right")
    math_lines = [
        (block, line)
        for block, line in lines
        if id(line) in cases
        or (
            _is_math_line(line, body_family, _set_off(line, edges, right_edges))
            and not _shares_row_with_text(line, lines, body_family, cases)
            and not _ends_a_paragraph(block, line, body_family)
            and not _in_a_text_row(line, lines, edges, body_family, content.width / 2)
        )
    ]
    number_lines = [(block, line) for block, line in lines if _NUMBER_ONLY.match(line.text.strip())]
    regions = _group_lines(math_lines, number_lines, body_size, content.width, lines)
    if not regions:
        return []

    glyphs = _page_glyphs(page, names, body_family, trace)
    rules = _rules(page)
    found: list[DisplayMath] = []
    used: set[int] = set()
    taken: set[int] = set()
    for rect, members in regions:
        zone = rect.expand(0.8)
        mine = [line.rect for _, line in members]
        others = [
            line.rect
            for _, line in lines
            if line.rect.intersection_area(zone) > 0 and all(line is not m for _, m in members)
        ]
        inside = [
            g
            for g in glyphs
            if id(g) not in taken
            and zone.contains_point(g.cx, _glyph_mid(g))
            and not _belongs_to(g, others, mine)
        ]
        taken.update(id(g) for g in inside)
        bars = [r for r in rules if zone.contains_point(*r.center)]
        if not inside:
            continue
        for math in _build_equations(inside, bars, body_size):
            math.lines = [line for _, line in members]
            found.append(math)
        used.update(id(line) for _, line in members)

    if used:
        _remove_lines(content, used)
    return found


def _brace_spans(glyphs: list[Item], body_size: float) -> list[Rect]:
    """Tall left braces (built from pieces in TeX's extension font)."""
    pieces = [g for g in glyphs if g.text == "{" and g.role in ("fence", "fence-ext")]
    spans: list[Rect] = []
    for g in sorted(pieces, key=lambda g: g.rect.y0):
        for i, r in enumerate(spans):
            if abs((r.x0 + r.x1) / 2 - g.cx) < 0.4 * g.size and g.rect.y0 - r.y1 < 0.5 * g.size:
                spans[i] = r.union(g.rect)
                break
        else:
            spans.append(g.rect)
    return [r for r in spans if r.height >= 1.5 * body_size]


def _belongs_to(g: Item, others: list[Rect], mine: list[Rect]) -> bool:
    """True if the glyph is part of a neighbouring line of text, not of this equation."""
    x, y = g.cx, g.cy
    if any(r.x0 <= x <= r.x1 and r.y0 <= y <= r.y1 for r in mine):
        return False
    return any(r.x0 <= x <= r.x1 and r.y0 + 0.5 <= y <= r.y1 - 0.5 for r in others)


def _glyph_mid(item: Item) -> float:
    # Hanging glyphs (big Σ) have their box below the origin; use the box middle.
    return item.cy


def _is_math_line(line: Line, body_family: str, set_off: bool = False) -> bool:
    """True if the line is display math.

    ``set_off`` means the line stands apart from the paragraph (indented, and
    not running to the right margin): then words are allowed when the line
    starts with math, as in cases ("1,  if k-th attempt of i is assigned").
    """
    if line.rotated or not line.font_chars:
        return False
    text = line.text.strip()
    if _NUMBER_ONLY.match(text):
        return False
    if re.fullmatch(r"[\d\s.,−\-–%]+", text) and len(re.findall(r"\d+", text)) >= 3:
        return False  # "0 200 400 600": tick labels of a chart
    if re.match(r"\d{1,3}:\s", text):
        return False  # "29: return x*": a numbered step of an algorithm
    total = sum(line.font_chars.values())
    definite = sum(n for f, n in line.font_chars.items() if MATH_FONT.search(f))
    body = sum(n for f, n in line.font_chars.items() if font_family(f) == body_family)
    # Raised or lowered letters in the text font are scripts ("T_worst"), and
    # "tanh" or a leading "where" are part of the math, not running prose.
    scripts = sum(len(t.strip()) for t, style in line.runs if style in ("sub", "sup"))
    definite += scripts
    body -= scripts
    body -= sum(len(w) for w in re.findall(r"[A-Za-z]+", text) if w in FUNCTION_NAMES)
    lead = re.match(r"(?:where|with|and|for|if|then|s\.t\.)\s", text)
    body -= len(lead.group(0)) if lead else 0
    symbols = sum(1 for ch in text if ch in _MATH_SYMBOLS)
    italic_vars = sum(n for f, n in line.font_chars.items() if _ITALIC_FONT.search(f))
    if definite == 0 and not (symbols and italic_vars):
        return False
    markers = "".join(t for t, st in line.runs if st == "sup")
    if (
        symbols == 0
        and re.fullmatch(r"[\s∗*†‡§¶\d,]+", markers or "x")
        and definite <= len(markers.strip()) * 2
    ):
        return False  # "Łukasz Kaiser∗": a name with a footnote mark
    algorithm_step = re.match(r"\d{1,3}:\s", text)
    first_style = next((st for t, st in line.runs if t.strip()), None)
    footnote = first_style == "sup" or text[:1] in "*∗†‡§¶"
    algorithm_step = algorithm_step or footnote
    if set_off and definite + symbols >= 2 and not algorithm_step and not _starts_with_prose(line):
        return True
    # Several ordinary words outside math fonts: a sentence (a caption, a label).
    plain_words = re.findall(r"[A-Za-z]{3,}", text)
    if len(plain_words) >= 3 and definite < 0.3 * total:
        return False
    # A displayed formula holds a word or two ("for all", "if", "subject to");
    # a sentence holds several, whatever its fonts. Count ordinary words only.
    # A number at the right ("(4.1)") marks a display, which may say "fixed" thrice.
    numbered_line = re.search(_EQ_NUM + r"\s*$", text) is not None
    if len(prose_words(line)) >= (6 if numbered_line else 3):
        return False
    # "(12)" at the end of the line is body type but belongs to the equation.
    numbered = re.search(_EQ_NUM + r"\s*$", text)
    body -= 4 if numbered else 0
    words = re.findall(r"[A-Za-z]{3,}", text)
    if body_family == "TEX-TEXT":
        # Body text is set in the same family as math roman: judge by math glyphs.
        return (definite + symbols) / total >= 0.35 and len(words) <= 4
    return body <= max(3, 0.25 * total)


def _shares_row_with_text(
    line: Line, lines: list[tuple[TextBlock, Line]], body_family, cases: set[int] = frozenset()
) -> bool:
    """True if body text sits on the same row, right next to it: inline math."""
    for _, other in lines:
        if other is line or id(other) in cases or _is_math_line(other, body_family):
            continue
        if _NUMBER_ONLY.match(other.text.strip()):
            continue
        if not re.search(r"[A-Za-z]{2,}", other.text):
            continue  # a lone "1" or "d": part of a fraction or a limit, not words
        overlap = min(line.rect.y1, other.rect.y1) - max(line.rect.y0, other.rect.y0)
        if overlap <= 0.4 * min(line.rect.height, other.rect.height):
            continue
        gap = max(other.rect.x0 - line.rect.x1, line.rect.x0 - other.rect.x1)
        if gap < 6:
            return True
    return False


def _left_edges(lines: list[tuple[TextBlock, Line]], side: str = "left") -> list[float]:
    """x positions where many full lines start (or end): the columns' margins."""
    widest = max((line.rect.width for _, line in lines), default=0.0)
    counts: dict[int, int] = {}
    for _, line in lines:
        if line.rect.width >= 0.6 * widest or line.rect.width >= 200:
            key = round(line.rect.x0 if side == "left" else line.rect.x1)
            counts[key] = counts.get(key, 0) + 1
    return [float(x) for x, n in counts.items() if n >= 3]


def _set_off(line: Line, left: list[float], right: list[float]) -> bool:
    """Indented from the margin and stopping short of the right one, like a display."""
    if any(abs(line.rect.x0 - x) <= 1.5 for x in left):
        return False
    numbered = re.search(_EQ_NUM + r"\s*$", line.text.strip()) is not None
    return numbered or not any(abs(line.rect.x1 - x) <= 1.5 for x in right)


def _in_a_text_row(line: Line, lines, edges: list[float], body_family: str, middle: float) -> bool:
    """True if ``line`` sits in a row of running text, so its math is inline.

    Displayed equations are centred or indented; a row that starts at the
    column's left margin with an ordinary word ("where N = ...", "Then ...")
    is a line of a paragraph, whatever the math in it. This holds for any
    typesetting system, so it does not depend on fonts.
    """
    row = [line]
    for _, other in lines:
        if other is line or not _same_side(line.rect, other.rect, middle):
            continue
        overlap = min(line.rect.y1, other.rect.y1) - max(line.rect.y0, other.rect.y0)
        if overlap > 0.5 * min(line.rect.height, other.rect.height):
            row.append(other)
    first = min(row, key=lambda ln: ln.rect.x0)
    at_margin = any(abs(first.rect.x0 - x) <= 1.5 for x in edges)
    return at_margin and _starts_with_prose(first)


def prose_words(line: Line) -> list[str]:
    """Ordinary words of plain text: not math variables, scripts or function names."""
    if line.runs:
        text = " ".join(t if style is None else " " for t, style in line.runs)
    else:
        text = line.text
    words = re.findall(r"(?<![A-Za-z\\])(?:[A-Za-z][a-z]+|[A-Z]{4,})(?![A-Za-z(])", text)
    return [w for w in words if w not in FUNCTION_NAMES and w.lower() not in _CONNECTIVES]


def _starts_with_prose(line: Line) -> bool:
    """'of the ...', 'Let s =', 'where N': an ordinary word, then a space.

    The word must be plain text: "E" with a small "edge" below it is a
    variable, not the word "Eedge".
    """
    text = line.text.strip()
    if line.runs:
        # The plain text before the first styled run (a variable, a script).
        plain = []
        for t, style in line.runs:
            if style is not None:
                break
            plain.append(t)
        text = "".join(plain).lstrip()
    word = re.match(r"([A-Za-z][a-z]+)(\s+\S|\s*$)", text)
    return bool(word) and word.group(1) not in FUNCTION_NAMES


def _ends_a_paragraph(block: TextBlock, line: Line, body_family: str) -> bool:
    """'A_i is' finishing a sentence: has body words and starts flush with the text."""
    body = sum(n for f, n in line.font_chars.items() if font_family(f) == body_family)
    if body == 0 or re.search(_EQ_NUM + r"\s*$", line.text):
        return False
    return any(
        other is not line
        and not _is_math_line(other, body_family)
        and abs(other.rect.x0 - line.rect.x0) < 2
        for other in block.lines
    )


def _group_lines(math_lines, number_lines, body_size: float, page_width: float, all_lines=()):
    """Join math lines that belong to one display: stacked closely, or on one row."""
    middle = page_width / 2
    regions: list[tuple[Rect, list]] = [
        (line.rect, [(block, line)])
        for block, line in sorted(math_lines, key=lambda bl: (bl[1].rect.y0, bl[1].rect.x0))
    ]
    merged = True
    while merged:
        merged = False
        for i in range(len(regions)):
            for j in range(i + 1, len(regions)):
                if _belong_together(regions[i][0], regions[j][0], body_size, middle):
                    regions[i] = (regions[i][0].union(regions[j][0]), regions[i][1] + regions[j][1])
                    del regions[j]
                    merged = True
                    break
            if merged:
                break

    # Short fragments stacked against an equation: a lone denominator, a limit,
    # "max" over its variables, a row of references ("(43), (44),") in a system.
    in_math = {id(line) for _, line in math_lines}
    for block, line in all_lines:
        text = line.text.strip()
        if id(line) in in_math or _NUMBER_ONLY.match(text):
            continue
        fragment = len(text) <= 6 and not re.search(r"[A-Za-z]{3,}", text)
        operator = text in _LIMIT_WORDS or text in ("arg max", "arg min")
        references = _REFERENCE_ROW.match(text) is not None
        if not (fragment or operator or references):
            continue
        reach = 0.85 * body_size if references else 3
        for i, (rect, members) in enumerate(regions):
            if operator:
                stacked = any(
                    m.rect.horizontal_overlap(line.rect) > 0
                    and 0 <= m.rect.y0 - line.rect.y1 + 0.5 * body_size < body_size
                    for _, m in members
                )
            else:
                stacked = (
                    rect.horizontal_overlap(line.rect) > 0 and rect.vertical_gap(line.rect) < reach
                )
            if stacked and _same_side(rect, line.rect, middle):
                regions[i] = (rect.union(line.rect), [*members, (block, line)])
                break

    for block, line in number_lines:
        for i, (rect, members) in enumerate(regions):
            overlap = min(rect.y1, line.rect.y1) - max(rect.y0, line.rect.y0)
            # Measure against the formula itself, not numbers already attached,
            # and against its own row when the display has several.
            formula = [m for _, m in members if not _NUMBER_ONLY.match(m.text.strip())]
            level = [
                m
                for m in formula
                if min(m.rect.y1, line.rect.y1) - max(m.rect.y0, line.rect.y0)
                > 0.3 * line.rect.height
            ]
            content_x1 = max((m.rect.x1 for m in level or formula), default=rect.x1)
            own = {id(m) for _, m in members}
            between = any(
                other is not line
                and id(other) not in own
                and content_x1 < other.rect.x0 < line.rect.x0
                and min(other.rect.y1, line.rect.y1) - max(other.rect.y0, line.rect.y0) > 0
                for _, other in all_lines
            )
            if overlap > 0.3 * line.rect.height and line.rect.x0 >= content_x1 - 1 and not between:
                regions[i] = (rect.union(line.rect), [*members, (block, line)])
                break
            # Too wide for its number: TeX sets it below, at the right margin.
            below = -0.6 * line.rect.height <= line.rect.y0 - rect.y1 < 0.8 * body_size
            below = below and line.rect.y1 > rect.y1
            if below and line.rect.x1 >= content_x1 - 2 and _same_side(rect, line.rect, middle):
                regions[i] = (rect.union(line.rect), [*members, (block, line)])
                break
    return _join_systems(regions, body_size, middle)


# "(43), (44)," or "(5), (17)": references to other equations, a row of a system.
_REFERENCE_ROW = re.compile(r"^(?:" + _EQ_NUM + r"\s*,?\s*){2,}$|^" + _EQ_NUM + r"\s*,$")
_SYSTEM_LABEL = re.compile(r"^(?:s\.\s?t\.|subject to|max|min|arg\s?max|arg\s?min)(?=\s|$)")


def _join_systems(regions, body_size: float, middle: float):
    """Join the parts of one aligned system that sit further apart than one equation.

    An optimisation problem ("max ... s.t. ...") or a run of sub-numbered
    rows ((47a), (47b), ...) is one display, even with room between its rows.
    The parts share a left edge: the column the rows are aligned on.
    """

    def formula(members):
        return [m for _, m in members if not _NUMBER_ONLY.match(m.text.strip())]

    def stems(members):
        found = set()
        for _, m in members:
            for number in re.findall(_EQ_NUM, m.text):
                if number[-2].isalpha():
                    found.add(number[1:-2])
        return found

    def labelled(members):
        return any(_SYSTEM_LABEL.match(m.text.strip()) for m in formula(members))

    out: list = []
    for rect, members in sorted(regions, key=lambda r: r[0].y0):
        target = None
        for i in range(len(out) - 1, -1, -1):
            above, above_members = out[i]
            if not _same_side(above, rect, middle):
                continue
            gap = rect.y0 - above.y1
            edge = any(
                abs(a.rect.x0 - b.rect.x0) <= 1.5
                for a in formula(above_members)
                for b in formula(members)
            )
            system = labelled(above_members) or bool(stems(above_members) & stems(members))
            if -0.5 * body_size <= gap <= 2.2 * body_size and edge and system:
                target = i
            break
        if target is None:
            out.append((rect, members))
        else:
            out[target] = (out[target][0].union(rect), out[target][1] + members)
    return out


def _belong_together(a: Rect, b: Rect, body_size: float, middle: float) -> bool:
    # Stacked: limits under a sum, the lines of a multi-line equation.
    if (a.horizontal_overlap(b) > 0 or _hgap(a, b) < 0.5 * body_size) and (
        a.vertical_gap(b) <= 0.85 * body_size
    ):
        return True
    # Side by side on one row, separated by a wide space ("x = 0,   if y > 1").
    overlap = min(a.y1, b.y1) - max(a.y0, b.y0)
    if not _same_side(a, b, middle):
        return False
    if overlap > 0.5 * min(a.height, b.height):
        return _hgap(a, b) < 5 * body_size
    # Partly level, close by: "P =" next to a fraction's numerator.
    return overlap > 0 and _hgap(a, b) < 1.5 * body_size


def _same_side(a: Rect, b: Rect, middle: float) -> bool:
    """In the same column of a two-column page (or either spans the middle)."""

    def spans(r: Rect) -> bool:
        return r.x0 < middle - 10 and r.x1 > middle + 10

    if spans(a) or spans(b):
        return True
    return (a.x1 <= middle + 10) == (b.x1 <= middle + 10)


def _hgap(a: Rect, b: Rect) -> float:
    return max(b.x0 - a.x1, a.x0 - b.x1, 0.0)


def _remove_lines(content: PageContent, used: set[int]) -> None:
    """Drop equation lines; text before and after an equation becomes two blocks."""
    blocks: list[TextBlock] = []
    for block in content.blocks:
        run: list[Line] = []
        for line in block.lines:
            if id(line) in used:
                if run:
                    blocks.append(TextBlock(page=block.page, lines=run, origin=block.origin))
                run = []
            else:
                run.append(line)
        if run:
            blocks.append(TextBlock(page=block.page, lines=run, origin=block.origin))
    content.blocks = blocks


def _rules(page: pymupdf.Page) -> list[Rect]:
    """Short horizontal bars: fraction lines (and radical overlines)."""
    rules: list[Rect] = []
    try:
        drawings = page.get_drawings()
    except Exception:
        return rules
    for d in drawings:
        r = Rect.from_any(d["rect"])
        if r.height <= 1.5 and r.width >= 3:
            rules.append(r)
    # Some TeX converters paint rules as tiny one-bit images instead of lines.
    try:
        images = page.get_image_info()
    except Exception:
        images = []
    for info in images:
        r = Rect.from_any(info["bbox"])
        if r.height <= 1.5 and r.width >= 3:
            rules.append(r)
    return rules


# --- Glyphs ---------------------------------------------------------------------------


def _may_be_brace(uc: int, font: str) -> bool:
    """A "{" or a piece of one: TeX's extension font, private-use or unknown codes."""
    return uc in (0x7B, 0xFFFD) or 0xE000 <= uc <= 0xF8FF or "CMEX" in font.upper()


def _page_glyphs(
    page: pymupdf.Page,
    names: FontNames,
    body_family: str,
    trace: list[dict],
    keep: Callable[[int, str], bool] | None = None,
) -> list[Item]:
    items: list[Item] = []
    for span in trace:
        font = span.get("font", "")
        size = float(span.get("size", 10.0))
        if size < 1.0:
            continue  # hidden data (e.g. LaTeXiT source stored in a figure)
        dx, dy = span.get("dir", (1, 0))
        if abs(dy) > 0.1 or dx < 0:
            continue
        italic = bool(_ITALIC_FONT.search(font)) or bool(span.get("flags", 0) & 2)
        math_font = bool(MATH_FONT.search(font))
        for uc, gid, origin, bbox in span["chars"]:
            if uc in (32, 160, 9) or (keep is not None and not keep(uc, font)):
                continue
            item = _glyph(page, names, font, size, uc, gid, origin, bbox, italic, math_font)
            if item is not None and uc == 0x2D and not math_font:
                # TeX sets minus in its symbol font; "-" in a text font is a hyphen ("k-th").
                item.role, item.node = "text", Tok("mtext", "-")
            if item is not None:
                item.font = font
                if not math_font and not italic and font_family(font) == body_family:
                    item.role = "text" if item.role in ("letter", "roman") else item.role
                items.append(item)
    return items


def _glyph(page, names, font, size, uc, gid, origin, bbox, italic, math_font) -> Item | None:
    ox, oy = float(origin[0]), float(origin[1])
    rect = Rect(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    ch = chr(uc)
    name = None
    if uc == 0xFFFD or "CMEX" in font.upper() or 0xE000 <= uc <= 0xF8FF:
        name = _SYMBOL_PIECES.get(uc) or names.lookup(page, font, gid)
    if name and name.startswith(("hatwide", "tildewide", "hatwider", "tildewider")):
        mark = "ˆ" if name.startswith("hat") else "˜"
        return Item(Tok("mo", mark), rect, oy, size, "accent", mark)
    if name:
        big = _big_glyph(name, ox, oy, rect, size)
        if big is not None:
            return big
        if uc == 0xFFFD or 0xE000 <= uc <= 0xF8FF:
            mapped = pymupdf.glyph_name_to_unicode(name)
            if not mapped or mapped == 0xFFFD or 0xE000 <= mapped <= 0xF8FF:
                return None
            ch = chr(mapped)
    elif uc == 0xFFFD:
        return None

    if math_font and ch in _TEX_UNICODE_SLIPS:
        ch = _TEX_UNICODE_SLIPS[ch]
    styled = _styled_letter(ch, font)
    if styled != ch:
        return Item(
            node=Tok("mi", styled), rect=rect, base=oy, size=size, role="letter", text=styled
        )
    if ch.isdigit():
        role, node = "digit", Tok("mn", ch)
    elif ch in _ACCENTS or (ch == "~" and "CMMI" in font.upper()):
        accent = "→" if ch == "~" and "CMMI" in font.upper() else _ACCENTS.get(ch, ch)
        role, node = "accent", Tok("mo", accent)
        ch = accent
    elif ch.isalpha():
        if italic or math_font:
            role, node = "letter", Tok("mi", ch)
        else:
            role, node = "roman", Tok("mi", ch)
    else:
        role, node = "sym", Tok("mo", _normal_symbol(ch))
    return Item(node=node, rect=rect, base=oy, size=size, role=role, text=ch)


# Math alphabets: TeX selects them by font, Unicode has a code point for each.
_ALPHABET_STARTS = {
    "bold": (0x1D400, 0x1D41A),
    "bold-italic": (0x1D468, 0x1D482),
    "script": (0x1D49C, 0x1D4B6),
    "fraktur": (0x1D504, 0x1D51E),
    "double-struck": (0x1D538, 0x1D552),
}
_ALPHABET_HOLES = {
    "script": dict(zip("BEFHILMRego", "ℬℰℱℋℐℒℳℛℯℊℴ", strict=True)),
    "fraktur": dict(zip("CHIRZ", "ℭℌℑℜℨ", strict=True)),
    "double-struck": dict(zip("CHNPQRZ", "ℂℍℕℙℚℝℤ", strict=True)),
}
_ALPHABET_FONT = [
    (re.compile(r"MSBM|BBold|Blackboard|DoubleStruck|bbm|dsrom", re.I), "double-struck"),
    (re.compile(r"EUF[MB]|Fraktur", re.I), "fraktur"),
    (re.compile(r"CMB?SY|RSFS|Script|Calligra|EUSM", re.I), "script"),
    (re.compile(r"CMMIB|BoldItalic.*Math", re.I), "bold-italic"),
    (re.compile(r"CMBX|CMB10", re.I), "bold"),
]
_TEX_ALPHABET = {
    "bold": r"\mathbf",
    "bold-italic": r"\boldsymbol",
    "script": r"\mathcal",
    "fraktur": r"\mathfrak",
    "double-struck": r"\mathbb",
}
_SPOKEN_ALPHABET = {
    "bold": "bold",
    "bold-italic": "bold",
    "script": "script",
    "fraktur": "fraktur",
    "double-struck": "double-struck",
}
_FROM_ALPHABET: dict[str, tuple[str, str]] = {}


def _styled_letter(ch: str, font: str) -> str:
    """'E' in TeX's blackboard font -> '𝔼'; 'N' in its symbol font -> '𝒩'."""
    if not ("A" <= ch <= "Z" or "a" <= ch <= "z"):
        return ch
    name = font.split("+", 1)[-1]
    for pattern, alphabet in _ALPHABET_FONT:
        if pattern.search(name):
            if alphabet in ("script", "double-struck") and ch.islower() and "MSBM" in name.upper():
                return ch  # MSBM's lowercase slots hold symbols, not letters
            hole = _ALPHABET_HOLES.get(alphabet, {}).get(ch)
            upper, lower = _ALPHABET_STARTS[alphabet]
            out = hole or chr((upper + ord(ch) - 65) if ch.isupper() else (lower + ord(ch) - 97))
            _FROM_ALPHABET[out] = (alphabet, ch)
            return out
    return ch


# Accent glyphs as TeX's fonts store them -> the accent they draw.
_ACCENTS = {
    "˜": "˜",
    "~": "˜",
    "ˆ": "ˆ",
    "^": "ˆ",
    "¯": "¯",
    "ˉ": "¯",
    "˙": "˙",
    "¨": "¨",
    "ˇ": "ˇ",
    "˘": "˘",
    "´": "´",
    "`": "`",
    "⃗": "→",
    "\u0303": "˜",
    "\u0302": "ˆ",
    "\u0304": "¯",
}
_ACCENT_TEX = {
    "˜": "tilde",
    "ˆ": "hat",
    "¯": "bar",
    "˙": "dot",
    "¨": "ddot",
    "ˇ": "check",
    "˘": "breve",
    "´": "acute",
    "`": "grave",
    "→": "vec",
}
_ACCENT_WIDE_TEX = {"˜": "widetilde", "ˆ": "widehat", "¯": "overline"}
_ACCENT_COMBINING = {
    "˜": "\u0303",
    "ˆ": "\u0302",
    "¯": "\u0304",
    "˙": "\u0307",
    "¨": "\u0308",
    "ˇ": "\u030c",
    "˘": "\u0306",
    "´": "\u0301",
    "`": "\u0300",
    "→": "\u20d7",
}
_ACCENT_SPOKEN = {
    "˜": "tilde",
    "ˆ": "hat",
    "¯": "bar",
    "˙": "dot",
    "¨": "double dot",
    "ˇ": "check",
    "˘": "breve",
    "´": "acute",
    "`": "grave",
    "→": "vector",
}


def _accents(items: list[Item], size: float) -> list[Item]:
    """An accent glyph over a letter ("Ã", "x̂", "ᾱ") becomes an accented base.

    TeX places the accent as its own glyph, raised and centred over the base.
    Font boxes are unreliable, so the base is the item whose horizontal span
    holds the accent's centre and whose baseline is at or below the accent's.
    A wide accent covers every item under it.
    """
    marks = [it for it in items if it.role == "accent"]
    if not marks:
        return items
    out = [it for it in items if it.role != "accent"]
    for mark in sorted(marks, key=lambda m: m.rect.x0):
        under = [
            it
            for it in out
            if it.base is not None
            and mark.base is not None
            and it.rect.x0 - 0.25 * it.size <= mark.cx <= it.rect.x1 + 0.25 * it.size
            and -0.15 * it.size <= it.base - mark.base <= 1.2 * it.size
            and it.role != "frac"
        ]
        if not under:
            continue  # a stray accent: drop it rather than show it beside a letter
        wide = mark.rect.width > 1.6 * max(u.rect.width for u in under)
        if wide:
            covered = [
                it
                for it in out
                if it.base is not None
                and mark.rect.x0 - 1 <= it.cx <= mark.rect.x1 + 1
                and abs(it.base - under[0].base) < 0.3 * it.size
            ]
            base_items = covered or under[:1]
        else:
            base_items = [min(under, key=lambda it: abs(it.cx - mark.cx))]
        first = base_items[0]
        node = Accent(
            base_items[0].node if len(base_items) == 1 else _row(base_items), mark.node.text
        )
        acc = Item(
            node,
            _bounds(base_items).union(mark.rect),
            first.base,
            first.size,
            first.role,
            first.text,
        )
        used = {id(it) for it in base_items}
        out = [it for it in out if id(it) not in used] + [acc]
    return out


# Characters some TeX-to-PDF converters write for math glyphs by mistake.
_TEX_UNICODE_SLIPS = {"ǫ": "ϵ", "ı": "ı"}


def _normal_symbol(ch: str) -> str:
    return {"-": "−", "∗": "*", "′": "′"}.get(ch, ch)


def _big_glyph(name: str, ox: float, oy: float, rect: Rect, size: float) -> Item | None:
    base_name = re.sub(r"(text|display)$", "", name)
    if base_name in _BIG_OPERATORS:
        depth = 1.4 if name.endswith("display") else 1.0
        if base_name in ("integral", "contintegral"):
            depth = 2.22 if name.endswith("display") else 1.11
        ink = Rect(ox, oy - 0.05 * size, max(rect.x1, ox + 0.6 * size), oy + depth * size)
        return Item(
            Tok("mo", _BIG_OPERATORS[base_name], large=True),
            ink,
            None,
            size,
            "op",
            _BIG_OPERATORS[base_name],
        )
    match = _FENCE_NAME.match(name)
    if match:
        kind, side, piece = match.groups()
        pair = _FENCES[kind]
        ch = pair[1] if side == "right" else pair[0]
        if kind in ("floor", "ceiling") and side is None:
            ch = pair[0]
        depth = _FENCE_DEPTH.get(piece, 1.2)
        ink = Rect(ox, oy - 0.05 * size, max(rect.x1, ox + 0.3 * size), oy + depth * size)
        role = "fence-ext" if piece == "ex" else "fence"
        return Item(Tok("mo", ch, large=True), ink, None, size, role, ch)
    if name.startswith(("vextend", "arrowvertex", "arrowhorizex", "braceex")):
        return Item(Tok("mo", ""), rect, None, size, "fence-ext", "")
    if name.startswith("radical"):
        depth = {"big": 1.2, "Big": 1.8, "bigg": 2.4, "Bigg": 3.0}.get(name[7:], 1.2)
        ink = Rect(ox, oy - 0.05 * size, max(rect.x1, ox + 0.8 * size), oy + depth * size)
        return Item(Tok("mo", "√", large=True), ink, None, size, "fence", "√")
    return None


def extension_char(name: str) -> str:
    """The character a TeX extension-font glyph stands for in running text.

    "summationtext" -> "∑", "parenleftbig" -> "(", "radicalbig" -> "√". Middle
    and bottom pieces of a tall bracket, and wide accents, give "" (one
    character per bracket; the accent is handled with its letter).
    """
    base_name = re.sub(r"(text|display)$", "", name)
    if base_name in _BIG_OPERATORS:
        return _BIG_OPERATORS[base_name]
    match = _FENCE_NAME.match(name)
    if match:
        kind, side, piece = match.groups()
        if piece in ("ex", "mid", "bt"):
            return ""
        pair = _FENCES[kind]
        return pair[1] if side == "right" else pair[0]
    if name.startswith("radical"):
        return "√"
    return ""


def resolve_extension_glyphs(page: pymupdf.Page, names: FontNames | None = None) -> list:
    """(font, x, y, character) for every unnamed extension-font glyph on the page."""
    names = names or FontNames()
    out = []
    for span in page.get_texttrace():
        font = span.get("font", "")
        if "CMEX" not in font.upper():
            continue
        for uc, gid, origin, _bbox in span["chars"]:
            if uc == 0xFFFD or 0xE000 <= uc <= 0xF8FF:
                name = names.lookup(page, font, gid)
                out.append((font, float(origin[0]), float(origin[1]), extension_char(name or "")))
    return out


# --- Building equations ------------------------------------------------------------------


def _build_equations(glyphs: list[Item], bars: list[Rect], body_size: float) -> list[DisplayMath]:
    glyphs, numbers = _take_numbers(glyphs)
    glyphs = _join_fences([g for g in glyphs if g.role != "fence-ext" or g.text])
    glyphs = [g for g in glyphs if g.role != "fence-ext"]
    main_size = _main_size(glyphs) or body_size
    items = _merge_tokens(glyphs)
    items = _accents(items, main_size)
    overlines, bars = _root_bars(items, bars, main_size)
    # Inside out: a fraction under a root, or a root in a denominator, is
    # always narrower than what holds it.
    steps = [(bar.width, "frac", bar) for bar in bars] + [
        (bar.width, "root", (root, bar)) for root, bar in overlines
    ]
    for _, kind, what in sorted(steps, key=lambda step: step[0]):
        if kind == "frac":
            items = _fractions(items, [what], main_size)
        else:
            items = _roots(items, [what], main_size)
    items = _limits(items)
    items = _cases(items, main_size)
    rows = _split_rows(items, main_size)
    if not rows:
        return []

    bases = [base for base, _ in rows]
    numbers = [(_snap(b, bases, main_size), n) for b, n in numbers]
    if _is_system(rows, numbers):
        return [_system(rows, numbers, main_size)]

    # One equation per number: rows up to and including a numbered row.
    groups: list[tuple[list[tuple[float, list[Item]]], str | None]] = []
    current: list[tuple[float, list[Item]]] = []
    for base, row_items in rows:
        current.append((base, row_items))
        number = next((n for b, n in numbers if abs(b - base) < 0.5 * main_size), None)
        if number:
            groups.append((current, number))
            current = []
    if current:
        if groups and not any(_has_content(r) for _, r in current):
            pass
        elif groups and len(numbers) > 0:
            last_rows, last_number = groups[-1]
            groups[-1] = (last_rows + current, last_number)
        else:
            groups.append((current, numbers[0][1] if len(numbers) == 1 and not groups else None))

    out: list[DisplayMath] = []
    for group_rows, number in groups:
        built = [_row(row_items, base) for base, row_items in group_rows]
        rect = _bounds([it for _, row_items in group_rows for it in row_items])
        node: object = built[0] if len(built) == 1 else built
        # Rows set flush left on the page stay flush left; others are centred.
        starts = [min(it.rect.x0 for it in row_items) for _, row_items in group_rows]
        align = "left" if max(starts) - min(starts) <= 1.5 else "center"
        out.append(
            DisplayMath(
                rect=rect,
                mathml=to_mathml(node, align=align),
                latex=to_latex(node),
                text=to_text(node),
                spoken=to_speech(node),
                number=number,
            )
        )
    return out


_SUBJECT_TO = re.compile(r"^(?:s\.\s?t\.?|subject\s+to)$")
_LABEL_TEXT = re.compile(r"^(?:s\.\s?t\.?|subject\s+to|where|with)$")


def _is_label(it: Item) -> bool:
    """'max' with its variables below, or 's.t.': the label column of a system."""
    node = it.node
    if isinstance(node, Limits):
        return isinstance(node.base, Tok) and node.base.text in _LIMIT_WORDS
    if isinstance(node, Tok) and node.text.strip() in _LIMIT_WORDS:
        return True
    return isinstance(node, Tok) and _LABEL_TEXT.match(node.text.strip()) is not None


def _is_system(rows: list[tuple[float, list[Item]]], numbers: list[tuple[float, str]]) -> bool:
    """An optimisation problem, or rows numbered (47a), (47b), ...: one aligned display."""
    if len(rows) < 2:
        return False
    led = sum(1 for _, items in rows if items and _is_label(min(items, key=lambda it: it.rect.x0)))
    stems = [n[:-1] for _, n in numbers if n[-1:].isalpha()]
    lettered = len(stems) >= 2 and len(set(stems)) == 1
    return lettered or (led >= 1 and len(numbers) != 1 and _labels_a_column(rows))


def _labels_a_column(rows: list[tuple[float, list[Item]]]) -> bool:
    """True if a leading label sits left of where the other rows start ("s.t." before them)."""
    starts = []
    for _, items in rows:
        ordered = sorted(items, key=lambda it: it.rect.x0)
        content = [it for it in ordered if not _is_label(it)]
        if content:
            starts.append(content[0].rect.x0)
    labels = [
        min(items, key=lambda it: it.rect.x0)
        for _, items in rows
        if items and _is_label(min(items, key=lambda it: it.rect.x0))
    ]
    return bool(starts) and any(label.rect.x1 <= min(starts) + 1 for label in labels)


def _system(
    rows: list[tuple[float, list[Item]]], numbers: list[tuple[float, str]], size: float
) -> DisplayMath:
    def leading(ordered: list[Item], limit: float) -> int:
        k = 0
        while k < len(ordered) and _is_label(ordered[k]) and ordered[k].rect.x1 <= limit:
            k += 1
        return k

    ordered_rows = [(base, sorted(items, key=lambda it: it.rect.x0)) for base, items in rows]
    starts = [
        round(ordered[k].rect.x0)
        for _, ordered in ordered_rows
        if (k := leading(ordered, float("inf"))) < len(ordered)
    ]
    # The column: where most rows start (a continuation row is indented from it).
    column = min(starts, key=lambda x: (-sum(abs(x - y) <= 1.5 for y in starts), x))
    # A label sits left of the column; "s.t." inside a row is part of its content.
    split = []
    for base, ordered in ordered_rows:
        k = leading(ordered, column + 1)
        split.append((base, ordered[:k], ordered[k:]))
    out: list[tuple[Row | None, Row, str | None]] = []
    for base, label, content in split:
        built = _row(content, base) if content else Row()
        if content and content[0].rect.x0 - column > 0.8 * size:
            built = Row([Tok("mo", " "), *built.items])
        number = next((n for b, n in numbers if abs(b - base) < 0.5 * size), None)
        out.append((_row(label, base) if label else None, built, number))
    node = System(out)
    tagged = [n for _, _, n in out if n]
    number = None
    if tagged:
        number = tagged[0] if len(tagged) == 1 else f"{tagged[0]}–{tagged[-1]}"
    return DisplayMath(
        rect=_bounds([it for _, items in rows for it in items]),
        mathml=to_mathml(node),
        latex=to_latex(node),
        text=to_text(node),
        spoken=to_speech(node),
        number=number,
        row_numbers=[n for _, _, n in out] if len(tagged) > 1 else [],
    )


def _snap(number_base: float, bases: list[float], size: float) -> float:
    """A number on its own line below the equation belongs to the row above it."""
    if any(abs(b - number_base) < 0.5 * size for b in bases):
        return number_base
    above = [b for b in bases if b < number_base]
    return max(above) if above else number_base


def _has_content(items: list[Item]) -> bool:
    return any(it.text.strip() not in ("", ".", ",") for it in items)


def _bounds(items: list[Item]) -> Rect:
    rect = items[0].rect
    for it in items[1:]:
        rect = rect.union(it.rect)
    return rect


def _main_size(items: list[Item]) -> float:
    weights: dict[float, int] = {}
    for it in items:
        if it.base is not None:
            key = round(it.size, 1)
            weights[key] = weights.get(key, 0) + 1
    if not weights:
        return 0.0
    # The largest size used by a good share of the glyphs (not an odd big symbol).
    total = sum(weights.values())
    common = [s for s, n in weights.items() if n >= max(2, 0.1 * total)]
    return max(common) if common else max(weights, key=lambda k: weights[k])


def _take_numbers(glyphs: list[Item]) -> tuple[list[Item], list[tuple[float, str]]]:
    """Remove '(12)' equation numbers sitting apart at the right of a row."""
    numbers: list[tuple[float, str]] = []
    rows: list[list[Item]] = []
    for g in sorted((g for g in glyphs if g.base is not None), key=lambda g: g.base):
        if rows and abs(rows[-1][0].base - g.base) < 0.25 * g.size:
            rows[-1].append(g)
        else:
            rows.append([g])
    removed: set[int] = set()
    full = max((g.size for g in glyphs), default=10.0)
    for row in rows:
        row.sort(key=lambda g: g.rect.x0)
        if row[-1].size < 0.85 * full:
            continue  # "(1)" in W^(1): a script, never an equation number
        for k in range(3, min(9, len(row)) + 1):
            tail = row[-k:]
            text = "".join(g.text for g in tail)
            if not _NUMBER_ONLY.match(text):
                continue
            before = row[:-k]
            gap = tail[0].rect.x0 - (before[-1].rect.x1 if before else tail[0].rect.x0 - 99)
            if gap > 0.3 * tail[0].size or not before:
                numbers.append((tail[0].base, text.strip("()")))
                removed.update(id(g) for g in tail)
            break
    return [g for g in glyphs if id(g) not in removed], numbers


def _join_fences(glyphs: list[Item]) -> list[Item]:
    """Stack the pieces of a tall bracket (top, extenders, bottom) into one."""
    fences = [g for g in glyphs if g.role in ("fence", "fence-ext") and g.text]
    others = [g for g in glyphs if g not in fences]
    joined: list[Item] = []
    for g in sorted(fences, key=lambda g: g.rect.y0):
        for j in joined:
            if (
                j.text == g.text
                and abs(j.cx - g.cx) < 0.4 * g.size
                and (g.rect.y0 - j.rect.y1 < 0.5 * g.size)
            ):
                j.rect = j.rect.union(g.rect)
                break
        else:
            g.role = "fence"
            joined.append(g)
    return others + joined


_NEGATED = dict(zip("∈=⊂⊆≤≥∃≡∼", "∉≠⊄⊈≰≱∄≢≁", strict=True))


def _negations(glyphs: list[Item]) -> list[Item]:
    """TeX draws "∉" as "∈" with a slash laid over it: make it one symbol."""
    slashes = [g for g in glyphs if g.text in ("/", "\u0338", "̸")]
    if not slashes:
        return glyphs
    dropped: set[int] = set()
    for slash in slashes:
        for g in glyphs:
            over = g.text in _NEGATED and g.rect.x0 - 1 <= slash.cx <= g.rect.x1 + 1
            level = min(g.rect.y1, slash.rect.y1) - max(g.rect.y0, slash.rect.y0)
            if over and level > 0.5 * g.rect.height:
                g.text = _NEGATED[g.text]
                g.node = Tok("mo", g.text)
                dropped.add(id(slash))
                break
    return [g for g in glyphs if id(g) not in dropped]


def _merge_tokens(glyphs: list[Item]) -> list[Item]:
    """Digits into numbers; upright letters into words ("log", "max", "comp")."""
    glyphs = _negations(glyphs)
    out: list[Item] = []
    for g in sorted(glyphs, key=lambda g: (g.base if g.base is not None else g.rect.y0, g.rect.x0)):
        prev = out[-1] if out else None
        if (
            prev is not None
            and prev.base is not None
            and g.base is not None
            and (abs(prev.base - g.base) < 0.15 * g.size and abs(prev.size - g.size) < 0.5)
        ):
            gap = g.rect.x0 - prev.rect.x1
            if gap < 0.25 * g.size and gap > -0.5 * g.size:
                if prev.role == "number" and (g.role == "digit" or (g.text == "." and True)):
                    _extend(prev, g, "mn")
                    continue
                if prev.role == "digit" and (g.role == "digit" or g.text == "."):
                    prev.role = "number"
                    _extend(prev, g, "mn")
                    continue
                if prev.role in ("roman", "word") and g.role == "roman":
                    prev.role = "word"
                    _extend(prev, g, "mi")
                    continue
                if (
                    prev.role in ("letter", "iword")
                    and g.role == "letter"
                    and prev.font == g.font
                    and not MATH_FONT.search(g.font or "")
                    and gap < 0.12 * g.size
                ):
                    # Italic letters of a text font, set tight: possibly a word.
                    prev.role = "iword"
                    _extend(prev, g, "mi")
                    continue
            if (
                prev.role in ("text", "textrun")
                and g.role in ("text", "sym", "digit")
                and (-0.5 * g.size < gap < 0.6 * g.size)
                and g.font == prev.font
            ):
                prev.role = "textrun"
                prev.text += (" " if gap > 0.15 * g.size else "") + g.text
                prev.node = Tok("mtext", prev.text)
                prev.rect = prev.rect.union(g.rect)
                continue
        if g.role == "text":
            g.node = Tok("mtext", g.text)
        out.append(g)

    out = _phrases(out)
    for it in out:
        if it.role == "iword":
            # Four or more italic letters set tight in a text font: a word.
            if len(it.text) >= 4:
                it.role, it.node = "textrun", Tok("mtext", it.text)
            else:
                it.role, it.node = "letter", Row([Tok("mi", c) for c in it.text])
        if it.role == "number" and it.text.endswith("."):
            it.text = it.text[:-1]
            it.node = Tok("mn", it.text)
            out.append(Item(Tok("mo", "."), it.rect, it.base, it.size, "sym", "."))
        if it.role == "word":
            # Upright letters: a function name ("log") or a label ("comp", "EC").
            it.node = Tok("mi", it.text)
    return out


_CONNECTIVES = {
    "for",
    "all",
    "if",
    "and",
    "or",
    "where",
    "otherwise",
    "with",
    "when",
    "as",
    "else",
    "then",
    "subject",
    "to",
    "s.t.",
    "such",
    "that",
    "is",
    "are",
    "of",
    "in",
    "on",
    "at",
}


def _wordlike(it: Item) -> bool:
    if it.role in ("textrun", "text"):
        return True
    if it.role == "iword" and len(it.text) >= 4:
        return True
    return it.role in ("word", "roman") and (
        it.text in _CONNECTIVES or (len(it.text) >= 3 and it.text not in FUNCTION_NAMES)
    )


def _phrases(items: list[Item]) -> list[Item]:
    """Join words set side by side on the main line into spaced text ("for all")."""
    out: list[Item] = []
    for it in sorted(items, key=lambda g: (g.base if g.base is not None else g.rect.y0, g.rect.x0)):
        prev = out[-1] if out else None
        if (
            prev is not None
            and prev.base is not None
            and it.base is not None
            and abs(prev.base - it.base) < 0.15 * it.size
            and abs(prev.size - it.size) < 0.5
            and _wordlike(prev)
            and _wordlike(it)
            # "for all" joins; "where" + the variable "head" does not.
            and (prev.role != "word" or prev.text in _CONNECTIVES)
            and (it.role != "word" or it.text in _CONNECTIVES)
            and -0.2 * it.size < it.rect.x0 - prev.rect.x1 < 0.6 * it.size
        ):
            space = " " if it.rect.x0 - prev.rect.x1 > 0.12 * it.size else ""
            prev.text = prev.text + space + it.text
            prev.role = "textrun"
            prev.node = Tok("mtext", prev.text)
            prev.rect = prev.rect.union(it.rect)
            continue
        if it.role == "word" and it.text in _CONNECTIVES:
            it.role, it.node = "textrun", Tok("mtext", it.text)
        out.append(it)
    return out


def _extend(prev: Item, g: Item, kind: str) -> None:
    prev.text += g.text
    prev.node = Tok(kind, prev.text)
    prev.rect = prev.rect.union(g.rect)


def _cases(items: list[Item], size: float) -> list[Item]:
    """A tall { with rows to its right: cases, each split into value and condition."""
    braces = [
        it for it in items if it.role == "fence" and it.text == "{" and it.rect.height >= 1.5 * size
    ]
    for brace in braces:
        inside = [
            it
            for it in items
            if it is not brace
            and it.rect.x0 >= brace.rect.x1 - 1
            and brace.rect.y0 <= it.cy <= brace.rect.y1
        ]
        rows = _split_rows(inside, size)
        if len(rows) < 2:
            continue
        table: list[list[Row]] = []
        for base, row_items in rows:
            ordered = sorted(row_items, key=lambda it: it.rect.x0)
            gaps = [
                (ordered[k].rect.x0 - max(o.rect.x1 for o in ordered[:k]), k)
                for k in range(1, len(ordered))
            ]
            widest = max(gaps, default=(0.0, 0))
            if widest[0] > 0.8 * size:
                k = widest[1]
                table.append([_row(ordered[:k], base), _row(ordered[k:], base)])
            else:
                table.append([_row(ordered, base)])
        used = {id(it) for it in inside} | {id(brace)}
        node = Item(
            Cases(table),
            brace.rect.union(_bounds(inside)),
            (brace.rect.y0 + brace.rect.y1) / 2 + 0.25 * size,
            size,
            "cases",
            "{",
        )
        items = [it for it in items if id(it) not in used] + [node]
    return items


def _root_bars(
    items: list[Item], bars: list[Rect], main_size: float
) -> tuple[list[tuple[Item, Rect]], list[Rect]]:
    """Pair each √ with the rule over its radicand; the other rules are fraction bars.

    TeX draws the root's overline as a rule starting at the top right of the
    √ sign; that rule must not be read as a fraction bar.
    """
    pairs: list[tuple[Item, Rect]] = []
    for root in (it for it in items if it.text == "√"):
        size = root.size or main_size
        # Font boxes are unreliable for TeX's √, which hangs below its origin:
        # its overline starts level with the origin or with the box top.
        tops = [root.rect.y0] + ([root.base] if root.base is not None else [])
        over = [
            bar
            for bar in bars
            if abs(bar.x0 - root.rect.x1) < 0.5 * size
            and min(abs((bar.y0 + bar.y1) / 2 - t) for t in tops) < 0.45 * size
        ]
        if not over:
            continue
        bar = min(over, key=lambda b: abs(b.x0 - root.rect.x1))
        pairs.append((root, bar))
        bars = [b for b in bars if b is not bar]
    return pairs, bars


def _main_base(items: list[Item]) -> float | None:
    """The baseline of the full-size items (not of a script that happens to come first)."""
    sized = [it for it in items if it.base is not None]
    if not sized:
        return None
    top = max(it.size for it in sized)
    bases = sorted(it.base for it in sized if it.size >= 0.85 * top)
    return bases[len(bases) // 2]


def _roots(items: list[Item], pairs: list[tuple[Item, Rect]], main_size: float) -> list[Item]:
    """Build square roots, innermost first, once fractions inside them exist."""
    for root, bar in sorted(pairs, key=lambda p: p[1].width):
        if all(it is not root for it in items):
            continue
        size = root.size or main_size
        y = (bar.y0 + bar.y1) / 2
        body = [
            it
            for it in items
            if it is not root
            and bar.x0 - 1 <= it.cx <= bar.x1 + 1
            and it.rect.y0 >= y - 1
            and it.rect.y0 < max(root.rect.y1, (root.base or root.rect.y1) + size)
        ]
        if not body:
            continue
        used = {id(it) for it in body} | {id(root)}
        base = _main_base(body) or root.base
        node = Item(
            Sqrt(_row(body, base)),
            root.rect.union(bar).union(_bounds(body)),
            base,
            max(it.size for it in body),
            "sqrt",
            "√",
        )
        items = [it for it in items if id(it) not in used] + [node]
    return items


def _fractions(items: list[Item], bars: list[Rect], main_size: float) -> list[Item]:
    for bar in sorted(bars, key=lambda r: r.width):
        y = (bar.y0 + bar.y1) / 2
        within = [it for it in items if bar.x0 - 1 <= it.cx <= bar.x1 + 1 and it.base is not None]
        num = _grow(
            [it for it in within if y - 1.3 * main_size < it.base < y - 0.1],
            [it for it in within if it.base < y],
        )
        den = _grow(
            [it for it in within if y + 0.1 < it.base < y + 1.6 * main_size],
            [it for it in within if it.base > y],
        )
        # Hanging pieces (a small Σ inside a numerator) are claimed by position.
        floating = [it for it in items if it.base is None and bar.x0 - 1 <= it.cx <= bar.x1 + 1]
        num += [it for it in floating if it.rect.y1 <= y + 1 and y - it.rect.y1 < main_size]
        den += [it for it in floating if it.rect.y0 >= y - 1 and it.rect.y0 - y < main_size]
        if not num or not den:
            continue
        used = {id(it) for it in num + den}
        size = max(it.size for it in num + den)
        frac = Item(
            Frac(_row(num), _row(den)),
            _bounds(num + den).union(bar),
            y + 0.25 * size,
            size,
            "frac",
        )
        items = [it for it in items if id(it) not in used] + [frac]
    return items


def _grow(seed: list[Item], pool: list[Item]) -> list[Item]:
    """Add items that sit on the same rows as the seed (its scripts, its neighbours)."""
    if not seed:
        return []
    chosen = list(seed)
    rect = _bounds(chosen)
    changed = True
    while changed:
        changed = False
        for it in pool:
            if it in chosen:
                continue
            overlap = min(rect.y1, it.rect.y1) - max(rect.y0, it.rect.y0)
            if overlap > 0.3 * it.rect.height:
                chosen.append(it)
                rect = rect.union(it.rect)
                changed = True
    return chosen


def _limits(items: list[Item]) -> list[Item]:
    """Attach the small rows under and over Σ, Π, ∫ and max/min/lim."""
    for it in items:
        # "max" in the text font (when body and math share one) is the operator too.
        if it.role in ("text", "textrun") and it.text.strip() in _LIMIT_WORDS:
            it.role, it.text = "word", it.text.strip()
            it.node = Tok("mi", it.text)
    ops = [it for it in items if it.role == "op" or (it.role == "word" and it.text in _LIMIT_WORDS)]
    ops.sort(key=lambda o: o.cx)
    bounds_of: dict[tuple[int, ...], list[tuple[float, float]]] = {}

    def nearest_op(it: Item, op: Item) -> Item:
        # Only operators on the same line as ``op``: in a system, sums on
        # different rows line up in one column, and the upper one (handled
        # first) takes its limits before the lower one can.
        near = [o for o in ops if min(o.rect.y1, op.rect.y1) - max(o.rect.y0, op.rect.y0) > 0]
        key = tuple(id(o) for o in near)
        if key not in bounds_of:
            bounds_of[key] = _limit_bounds(near, items)
        for o, (lo, hi) in zip(near, bounds_of[key], strict=True):
            if lo <= it.cx < hi:
                return o
        return min(near, key=lambda o: abs(o.cx - it.cx))

    for op in sorted(ops, key=lambda it: (it.rect.y0, it.rect.x0)):
        if op not in items:
            continue
        if op.role == "op" and op.rect.height < 1.25 * op.size:
            # A text-style operator (a short glyph, as in a line of text) sets
            # its limits beside it as scripts; what is above or below it
            # belongs to the rows around it.
            continue
        others = [
            it for it in items if it is not op and it.role != "op" and nearest_op(it, op) is op
        ]
        under = _limit_row(
            op,
            [
                it
                for it in others
                if it.rect.y0 >= op.rect.y1 - 0.2 * op.size
                and it.rect.y0 - op.rect.y1 < 0.6 * op.size
                and _small(it, op)
            ],
        )
        over = []
        if op.role == "op":
            over = _limit_row(
                op,
                [
                    it
                    for it in others
                    if it.rect.y1 <= op.rect.y0 + 0.2 * op.size
                    and op.rect.y0 - it.rect.y1 < 0.6 * op.size
                    # Script size: a full-size fraction above is the row before.
                    and it.size <= op.size * 0.9
                ],
            )
        if not under and not over:
            continue
        used = {id(it) for it in under + over}
        node = Limits(op.node, _row(under) if under else None, _row(over) if over else None)
        built = Item(node, _bounds([op, *under, *over]), op.base, op.size, "op", op.text)
        items = [it for it in items if id(it) not in used and it is not op] + [built]
    return items


def _limit_bounds(ops: list[Item], items: list[Item]) -> list[tuple[float, float]]:
    """Where the limits of one operator end and the next one's begin.

    Limits of neighbouring sums (Σ_{h∈pred(i)} Σ_{b∈A_h}) can touch; the split
    is the widest gap between the two operators' centres.
    """
    cuts = [float("-inf")]
    for left, right in zip(ops, ops[1:], strict=False):
        between = sorted(
            (
                it
                for it in items
                if left.cx < it.cx < right.cx
                and it.role != "op"
                and (it.rect.y0 > left.rect.y1 - 2 or it.rect.y1 < left.rect.y0 + 2)
            ),
            key=lambda it: it.rect.x0,
        )
        cut = (left.cx + right.cx) / 2
        widest = -1.0
        for a, b in zip(between, between[1:], strict=False):
            if b.rect.x0 - a.rect.x1 > widest:
                widest, cut = b.rect.x0 - a.rect.x1, (a.rect.x1 + b.rect.x0) / 2
        cuts.append(cut)
    cuts.append(float("inf"))
    return list(zip(cuts, cuts[1:], strict=False))


def _small(it: Item, op: Item) -> bool:
    return it.size <= op.size * 0.9 or it.role == "frac"


def _limit_row(op: Item, candidates: list[Item]) -> list[Item]:
    """The run of items under (or over) the operator, joined left and right."""
    if not candidates:
        return []
    candidates.sort(key=lambda it: it.rect.x0)
    hits = [it for it in candidates if it.rect.x1 > op.rect.x0 - 1 and it.rect.x0 < op.rect.x1 + 1]
    if not hits:
        return []
    row = set(map(id, hits))
    lo, hi = min(it.rect.x0 for it in hits), max(it.rect.x1 for it in hits)
    changed = True
    while changed:
        changed = False
        for it in candidates:
            if id(it) in row:
                continue
            inside = lo - 1 <= it.rect.x0 and it.rect.x1 <= hi + 1
            if (
                inside
                or -1 < it.rect.x0 - hi < 0.5 * it.size
                or -1 < lo - it.rect.x1 < 0.5 * it.size
            ):
                row.add(id(it))
                lo, hi = min(lo, it.rect.x0), max(hi, it.rect.x1)
                changed = True
    return [it for it in candidates if id(it) in row]


def _split_rows(items: list[Item], main_size: float) -> list[tuple[float, list[Item]]]:
    """Group items into the rows of a (possibly multi-line) equation."""
    anchors = sorted(it.base for it in items if it.base is not None and it.size >= 0.85 * main_size)
    if not anchors:
        anchors = sorted(it.base for it in items if it.base is not None)
    if not anchors:
        return []
    baselines: list[list[float]] = [[anchors[0]]]
    for b in anchors[1:]:
        if b - baselines[-1][-1] < 0.5 * main_size:
            baselines[-1].append(b)
        else:
            baselines.append([b])
    centers = [sorted(group)[len(group) // 2] for group in baselines]

    rows: dict[float, list[Item]] = {c: [] for c in centers}
    bases = [it for it in items if it.base is not None and it.size >= 0.85 * main_size]
    for it in items:
        left = None
        if it.base is not None and it.size < 0.85 * main_size:
            near = [
                b
                for b in bases
                if -0.3 * main_size < it.rect.x0 - b.rect.x1 < 0.3 * main_size
                and abs(b.base - it.base) < 0.8 * main_size
            ]
            left = max(near, key=lambda b: b.rect.x1) if near else None
        if left is not None:
            target = min(centers, key=lambda c: abs(c - left.base))
        elif it.base is not None:
            target = min(centers, key=lambda c: abs(c - it.base))
        else:
            axis = it.cy
            target = min(centers, key=lambda c: abs((c - 0.25 * main_size) - axis))
        rows[target].append(it)
    return [(c, rows[c]) for c in centers if rows[c]]


def _row(items: list[Item], base: float | None = None) -> Row:
    """Lay out one row: base items left to right, scripts attached to their base."""
    if not items:
        return Row()
    if base is None:
        sized = [it for it in items if it.base is not None]
        if sized:
            biggest = max(it.size for it in sized)
            on = sorted(it.base for it in sized if it.size >= biggest - 0.5)
            base = on[len(on) // 2]
        else:
            base = max(items, key=lambda it: it.size).cy
    size = max(
        (it.size for it in items if it.base is not None and abs(it.base - base) < 1),
        default=max(it.size for it in items),
    )

    def place(it: Item) -> str:
        if it.base is None or it.role in ("frac", "op"):
            return "base"
        delta = it.base - base
        if it.size < 0.9 * size:
            if delta < -0.12 * size:
                return "sup"
            if delta > 0.08 * size:
                return "sub"
        elif delta < -0.3 * size:
            return "sup"
        elif delta > 0.25 * size:
            return "sub"
        return "base"

    ordered = sorted(items, key=lambda it: (it.rect.x0, it.rect.y0))
    out: list = []
    last_x1: float | None = None
    i = 0
    while i < len(ordered):
        it = ordered[i]
        role = place(it)
        if role == "base" or not out:
            prev_op = isinstance(out[-1], Tok) and out[-1].kind == "mo" if out else True
            if out and not prev_op and last_x1 is not None and it.rect.x0 - last_x1 > 1.2 * size:
                out.append(Tok("mo", " "))  # a quad: "x ≥ 0,   ∀i ∈ V"
            out.append(it.node)
            last_x1 = it.rect.x1
            i += 1
            continue
        # A run of scripts after a base: split into the sub and sup parts.
        sub: list[Item] = []
        sup: list[Item] = []
        while i < len(ordered) and place(ordered[i]) != "base":
            (sup if place(ordered[i]) == "sup" else sub).append(ordered[i])
            i += 1
        prev = out.pop()
        out.append(Scripts(prev, _row(sub) if sub else None, _row(sup) if sup else None))
        last_x1 = max([last_x1 or 0.0] + [x.rect.x1 for x in sub + sup])
    return Row(out)


# --- Output ------------------------------------------------------------------------------

_MATHML_NS = "http://www.w3.org/1998/Math/MathML"


_CELL = '<mtd style="text-align:{align};padding:{pad}">'


def to_mathml(node, display: bool = True, align: str = "center") -> str:
    if isinstance(node, list):
        cell = _CELL.format(align=align, pad="0.15em 0")
        body = (
            f'<mtable columnalign="{align}">'
            + "".join(f"<mtr>{cell}{_ml(r)}</mtd></mtr>" for r in node)
            + "</mtable>"
        )
    else:
        body = _ml(node)
    mode = ' display="block"' if display else ""
    return f'<math xmlns="{_MATHML_NS}"{mode}>{body}</math>'


def _ml_system(node: System) -> str:
    labels = any(label for label, _, _ in node.rows)
    numbers = any(number for _, _, number in node.rows)
    left = _CELL.format(align="right", pad="0.3em 0.75em 0.3em 0")
    middle = _CELL.format(align="left", pad="0.3em 0")
    right = _CELL.format(align="right", pad="0.3em 0 0.3em 2em").replace(
        "<mtd", '<mtd class="eq-tag"'
    )
    rows = []
    for label, content, number in node.rows:
        cells = f"{left}{_ml(label) if label else ''}</mtd>" if labels else ""
        cells += f"{middle}{_ml(content)}</mtd>"
        if numbers:
            tag = f"<mtext>({html.escape(number)})</mtext>" if number else ""
            cells += f"{right}{tag}</mtd>"
        rows.append(f"<mtr>{cells}</mtr>")
    return f'<mtable displaystyle="true">{"".join(rows)}</mtable>'


def _ml(node) -> str:
    if isinstance(node, System):
        return _ml_system(node)
    if isinstance(node, Tok):
        text = html.escape(node.text)
        if node.kind == "mo":
            if node.large and node.text in "()[]{}⟨⟩⌊⌋⌈⌉":
                return f'<mo stretchy="true">{text}</mo>'
            if node.large:
                return f'<mo largeop="true" movablelimits="false">{text}</mo>'
            if node.text in "()[]{}|‖⟨⟩":
                # Ordinary brackets keep their size (MathML would stretch them).
                return f'<mo stretchy="false">{text}</mo>'
            if node.text == " ":
                return '<mspace width="1em"></mspace>'
            return f"<mo>{text}</mo>"
        if node.kind == "mi" and len(node.text) > 1 and node.text not in FUNCTION_NAMES:
            return f'<mi mathvariant="normal">{text}</mi>'
        if node.kind == "mtext" and _is_phrase(node.text):
            # Words in a formula keep a space on each side, as \text{ for all } does.
            left, right = (p.replace(" ", "\u00a0") for p in _pads(node.text))
            return f"<mtext>{left}{text}{right}</mtext>"
        return f"<{node.kind}>{text}</{node.kind}>"
    if isinstance(node, Row):
        inner = "".join(_ml(n) for n in node.items)
        return inner if len(node.items) == 1 else f"<mrow>{inner}</mrow>"
    if isinstance(node, Frac):
        return f"<mfrac>{_wrap(node.num)}{_wrap(node.den)}</mfrac>"
    if isinstance(node, Sqrt):
        return f"<msqrt>{_ml(node.body)}</msqrt>"
    if isinstance(node, Accent):
        stretch = "" if isinstance(node.base, Tok) else ' stretchy="true"'
        mark = html.escape(node.mark)
        return f'<mover accent="true">{_wrap(node.base)}<mo{stretch}>{mark}</mo></mover>'
    if isinstance(node, Cases):
        cell = '<mtd style="text-align:left;padding:0.1em 1em 0.1em 0">'
        rows = "".join(
            "<mtr>" + "".join(f"{cell}{_ml(c)}</mtd>" for c in row) + "</mtr>" for row in node.rows
        )
        return f'<mrow><mo stretchy="true">{{</mo><mtable>{rows}</mtable></mrow>'

    if isinstance(node, Scripts):
        base = _wrap(node.base)
        if node.sub and node.sup:
            return f"<msubsup>{base}{_wrap(node.sub)}{_wrap(node.sup)}</msubsup>"
        if node.sub:
            return f"<msub>{base}{_wrap(node.sub)}</msub>"
        return f"<msup>{base}{_wrap(node.sup)}</msup>"
    if isinstance(node, Limits):
        base = _ml(node.base)
        if node.under and node.over:
            return f"<munderover>{base}{_wrap(node.under)}{_wrap(node.over)}</munderover>"
        if node.under:
            return f"<munder>{base}{_wrap(node.under)}</munder>"
        return f"<mover>{base}{_wrap(node.over)}</mover>"
    return ""


def _wrap(node) -> str:
    """MathML script elements need exactly one child per slot."""
    inner = _ml(node)
    if isinstance(node, Row) and len(node.items) != 1:
        return inner if inner.startswith("<mrow>") else f"<mrow>{inner}</mrow>"
    return inner


_LATEX = {
    "∑": r"\sum",
    "∏": r"\prod",
    "∐": r"\coprod",
    "∫": r"\int",
    "∮": r"\oint",
    "⋃": r"\bigcup",
    "⋂": r"\bigcap",
    "∈": r"\in",
    "∉": r"\notin",
    "≤": r"\le",
    "≥": r"\ge",
    "≠": r"\ne",
    "→": r"\to",
    "←": r"\leftarrow",
    "⇒": r"\Rightarrow",
    "⇔": r"\Leftrightarrow",
    "∀": r"\forall",
    "∃": r"\exists",
    "∞": r"\infty",
    "≜": r"\triangleq",
    "≈": r"\approx",
    "×": r"\times",
    "·": r"\cdot",
    "∪": r"\cup",
    "∩": r"\cap",
    "⊆": r"\subseteq",
    "⊂": r"\subset",
    "⊇": r"\supseteq",
    "⊃": r"\supset",
    "−": "-",
    "±": r"\pm",
    "…": r"\ldots",
    "ℓ": r"\ell",
    "∂": r"\partial",
    "∇": r"\nabla",
    "⋆": r"\star",
    "′": "'",
    "∅": r"\emptyset",
    "∝": r"\propto",
    "∼": r"\sim",
    "≡": r"\equiv",
    "¬": r"\neg",
    "∧": r"\wedge",
    "∨": r"\vee",
    "⊕": r"\oplus",
    "⊗": r"\otimes",
    "√": r"\sqrt{}",
    "{": r"\{",
    "}": r"\}",
    "⟨": r"\langle",
    "⟩": r"\rangle",
    "|": "|",
    "‖": r"\|",
    "ϕ": r"\phi",
    "φ": r"\varphi",
    "ϵ": r"\epsilon",
    "ε": r"\varepsilon",
    "ϑ": r"\vartheta",
}
for _ch, _word in SYMBOLS.items():
    if len(_ch) == 1 and _ch not in _LATEX and ("α" <= _ch.lower() <= "ω"):
        _name = _word.replace("capital ", "")
        _LATEX[_ch] = "\\" + (_name.capitalize() if _word.startswith("capital") else _name)


def to_latex(node) -> str:
    if isinstance(node, System):
        rows = []
        for label, content, number in node.rows:
            row = (_tex(label) if label else "") + " & " + _tex(content)
            rows.append(row + (r" & \text{(" + number + ")}" if number else ""))
        return r"\begin{aligned}" + r" \\ ".join(rows) + r"\end{aligned}"
    if isinstance(node, list):
        return r"\begin{aligned}" + r" \\ ".join(_tex(r) for r in node) + r"\end{aligned}"
    return _tex(node)


# Names LaTeX itself defines as operators (\\log, \\max); others use \\operatorname.
_LATEX_OPERATORS = {
    "log",
    "ln",
    "exp",
    "max",
    "min",
    "sup",
    "inf",
    "lim",
    "liminf",
    "limsup",
    "arg",
    "sin",
    "cos",
    "tan",
    "cot",
    "sec",
    "csc",
    "sinh",
    "cosh",
    "tanh",
    "det",
    "dim",
    "ker",
    "deg",
    "gcd",
    "Pr",
}


def _tex_alphabet(ch: str) -> str:
    """'𝔼' -> '\\mathbb{E}'; any other character as it is."""
    if ch in _FROM_ALPHABET:
        alphabet, letter = _FROM_ALPHABET[ch]
        return _TEX_ALPHABET[alphabet] + "{" + letter + "}"
    return ch


def _tex_escape(text: str) -> str:
    return re.sub(r"([_#%&$])", r"\\\1", text)


def _pads(text: str) -> tuple[str, str]:
    """Spaces around words in a formula: none before "-th" or after a comma."""
    if not _is_phrase(text):
        return "", ""
    stripped = text.strip()
    if _SUBJECT_TO.match(stripped):
        return "", " "  # "s.t. x ≥ 0": a space after, none before
    return (" " if stripped[:1].isalpha() else "", " " if stripped[-1:].isalnum() else "")


def _is_phrase(text: str) -> bool:
    """Words that read as words ("for all", "if"), not a one-word label ("model")."""
    stripped = text.strip()
    return " " in stripped or stripped in _CONNECTIVES or bool(_SUBJECT_TO.match(stripped))


def _tex(node) -> str:
    if isinstance(node, Tok):
        if node.kind == "mo" and node.text == " ":
            return r"\quad "
        if node.kind == "mtext":
            left, right = _pads(node.text)
            return r"\text{" + left + _tex_escape(node.text) + right + "}"
        if node.kind == "mi" and len(node.text) > 1:
            if node.text in _LATEX_OPERATORS:
                return "\\" + node.text + " "
            if node.text in FUNCTION_NAMES:
                return r"\operatorname{" + node.text + "}"
            return r"\mathrm{" + _tex_escape(node.text) + "}"
        out = "".join(_LATEX.get(c) or _tex_alphabet(c) for c in node.text)
        if node.large and node.text in "()[]⟨⟩":
            out = (r"\left" if node.text in "([⟨" else r"\right") + out
        return out + (" " if out.startswith("\\") and out[-1].isalpha() else "")
    if isinstance(node, Row):
        return "".join(_tex(n) for n in node.items).strip()
    if isinstance(node, Frac):
        return r"\frac{" + _tex(node.num) + "}{" + _tex(node.den) + "}"
    if isinstance(node, Sqrt):
        return r"\sqrt{" + _tex(node.body) + "}"
    if isinstance(node, Accent):
        wide = not isinstance(node.base, Tok) and node.mark in _ACCENT_WIDE_TEX
        command = _ACCENT_WIDE_TEX[node.mark] if wide else _ACCENT_TEX.get(node.mark, "hat")
        return "\\" + command + "{" + _tex(node.base) + "}"
    if isinstance(node, Cases):
        rows = r" \\ ".join(" & ".join(_tex(c) for c in row) for row in node.rows)
        return r"\begin{cases} " + rows + r" \end{cases}"
    if isinstance(node, Scripts):
        out = _group(node.base)
        if node.sub:
            out += "_{" + _tex(node.sub) + "}"
        if node.sup:
            out += "^{" + _tex(node.sup) + "}"
        return out
    if isinstance(node, Limits):
        out = _tex(node.base).strip()
        if node.under:
            out += "_{" + _tex(node.under) + "}"
        if node.over:
            out += "^{" + _tex(node.over) + "}"
        return out + " "
    return ""


def _group(node) -> str:
    out = _tex(node).strip()
    return out if isinstance(node, Tok) else "{" + out + "}"


def to_text(node) -> str:
    """A readable one-line form, used for search, notes and copying as text."""
    if isinstance(node, System):
        return "\n".join(
            " ".join(
                part
                for part in (
                    to_text(label) if label else "",
                    to_text(content).strip(),
                    f"({number})" if number else "",
                )
                if part
            )
            for label, content, number in node.rows
        )
    if isinstance(node, list):
        return "\n".join(to_text(r) for r in node)
    if isinstance(node, Tok):
        return node.text
    if isinstance(node, Row):
        out = ""
        for n in node.items:
            piece = to_text(n)
            spaced = isinstance(n, Tok) and (
                (n.kind == "mo" and n.text in "=≤≥<>≠≈≜∈+−→⇒±×")
                or (n.kind == "mtext" and _is_phrase(n.text))
            )
            out += f" {piece} " if spaced else piece
        return re.sub(r"\s+", " ", out).strip()
    if isinstance(node, Frac):
        return f"({to_text(node.num)})/({to_text(node.den)})"
    if isinstance(node, Accent):
        inner = to_text(node.base)
        mark = _ACCENT_COMBINING.get(node.mark, "")
        # Composed where Unicode has the letter ("Ã"), so search and copy work.
        return unicodedata.normalize("NFC", inner + mark if len(inner) == 1 else f"({inner}){mark}")
    if isinstance(node, Cases):
        return "{ " + "; ".join("  ".join(to_text(c) for c in row) for row in node.rows) + " }"
    if isinstance(node, Sqrt):
        inner = to_text(node.body)
        return f"√{inner}" if len(inner) == 1 else f"√({inner})"
    if isinstance(node, Scripts):
        out = to_text(node.base)
        if node.sub:
            sub = to_text(node.sub)
            out += f"_{sub}" if len(sub) == 1 else f"_{{{sub}}}"
        if node.sup:
            sup = to_text(node.sup)
            out += f"^{sup}" if len(sup) == 1 else f"^{{{sup}}}"
        return out
    if isinstance(node, Limits):
        out = to_text(node.base)
        if node.under:
            out += f"_{{{to_text(node.under)}}}"
        if node.over:
            out += f"^{{{to_text(node.over)}}}"
        return out + " "
    return ""


_SPOKEN_EXTRA = {
    "∑": "the sum",
    "∏": "the product",
    "∫": "the integral",
    "≜": "is defined as",
    "(": "open paren",
    ")": "close paren",
    "[": "open bracket",
    "]": "close bracket",
    "{": "open brace",
    "}": "close brace",
    ",": "comma",
    ".": "",
    "′": "prime",
    "…": "dot dot dot",
    "⋃": "the union",
    "⋂": "the intersection",
    "|": "bar",
}


def to_speech(node) -> str:
    return re.sub(r"\s+", " ", _say(node)).strip(" ,")


def _say_char(c: str) -> str:
    if c in _SPOKEN_EXTRA:
        return _SPOKEN_EXTRA[c]
    if c in _FROM_ALPHABET:
        alphabet, letter = _FROM_ALPHABET[c]
        return f"{_SPOKEN_ALPHABET[alphabet]} {letter}"
    return SYMBOLS.get(c, c)


def _say(node) -> str:
    if isinstance(node, System):
        return "; next line: ".join(
            " ".join(
                part
                for part in (
                    f"equation {number}:" if number else "",
                    _say(label) if label else "",
                    _say(content),
                )
                if part
            )
            for label, content, number in node.rows
        )
    if isinstance(node, list):
        return "; next line: ".join(_say(r) for r in node)
    if isinstance(node, Tok):
        if node.kind in ("mtext", "mn"):
            return node.text
        if node.kind == "mi" and len(node.text) > 1:
            return node.text
        return " ".join(_say_char(c) for c in node.text)
    if isinstance(node, Row):
        return " ".join(_say(n) for n in node.items)
    if isinstance(node, Accent):
        return f"{_say(node.base)} {_ACCENT_SPOKEN.get(node.mark, 'accent')}"
    if isinstance(node, Cases):
        parts = ["; ".join(" ".join(_say(c) for c in row) for row in node.rows)]
        return "the cases: " + parts[0] + "; end cases"
    if isinstance(node, Sqrt):
        inner = _say(node.body)
        return f"the square root of {inner}" + ("" if len(inner.split()) <= 2 else ", end root")
    if isinstance(node, Frac):
        num, den = _say(node.num), _say(node.den)
        if len(num.split()) <= 2 and len(den.split()) <= 2:
            return f"{num} over {den}"
        return f"the fraction {num}, over {den}, end fraction"
    if isinstance(node, Scripts):
        out = _say(node.base)
        if node.sub:
            out += f" sub {_say(node.sub)}"
        if node.sup:
            sup = _say(node.sup)
            if sup == "2":
                out += " squared"
            elif sup == "3":
                out += " cubed"
            else:
                out += f" superscript {sup}"
        return out + ","
    if isinstance(node, Limits):
        out = _say(node.base)
        if node.under:
            out += f" over {_say(node.under)}"
        if node.over:
            out += f" up to {_say(node.over)}"
        return out + " of"
    return ""
