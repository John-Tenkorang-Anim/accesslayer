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


# --- Finding display equations on a page ---------------------------------------------

_NUMBER_ONLY = re.compile(r"^\(\d{1,3}[a-z]?\)$")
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
    math_lines = [
        (block, line)
        for block, line in lines
        if _is_math_line(line, body_family)
        and not _shares_row_with_text(line, lines, body_family)
        and not _ends_a_paragraph(block, line, body_family)
    ]
    number_lines = [(block, line) for block, line in lines if _NUMBER_ONLY.match(line.text.strip())]
    regions = _group_lines(math_lines, number_lines, body_size, content.width, lines)
    if not regions:
        return []

    names = names or FontNames()
    glyphs = _page_glyphs(page, names, body_family)
    rules = _rules(page)
    found: list[DisplayMath] = []
    used: set[int] = set()
    taken: set[int] = set()
    for rect, members in regions:
        zone = rect.expand(0.8)
        inside = [
            g for g in glyphs if id(g) not in taken and zone.contains_point(g.cx, _glyph_mid(g))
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


def _glyph_mid(item: Item) -> float:
    # Hanging glyphs (big Σ) have their box below the origin; use the box middle.
    return item.cy


def _is_math_line(line: Line, body_family: str) -> bool:
    if line.rotated or not line.font_chars:
        return False
    text = line.text.strip()
    if _NUMBER_ONLY.match(text):
        return False
    total = sum(line.font_chars.values())
    definite = sum(n for f, n in line.font_chars.items() if MATH_FONT.search(f))
    body = sum(n for f, n in line.font_chars.items() if font_family(f) == body_family)
    symbols = sum(1 for ch in text if ch in _MATH_SYMBOLS)
    italic_vars = sum(n for f, n in line.font_chars.items() if _ITALIC_FONT.search(f))
    if definite == 0 and not (symbols and italic_vars):
        return False
    # Several ordinary words outside math fonts: a sentence (a caption, a label).
    plain_words = re.findall(r"[A-Za-z]{3,}", text)
    if len(plain_words) >= 3 and definite < 0.3 * total:
        return False
    # "(12)" at the end of the line is body type but belongs to the equation.
    numbered = re.search(r"\(\d{1,3}[a-z]?\)\s*$", text)
    body -= 4 if numbered else 0
    words = re.findall(r"[A-Za-z]{3,}", text)
    if body_family == "TEX-TEXT":
        # Body text is set in the same family as math roman: judge by math glyphs.
        return (definite + symbols) / total >= 0.35 and len(words) <= 4
    return body <= max(3, 0.25 * total)


def _shares_row_with_text(line: Line, lines: list[tuple[TextBlock, Line]], body_family) -> bool:
    """True if body text sits on the same row, right next to it: inline math."""
    for _, other in lines:
        if other is line or _is_math_line(other, body_family):
            continue
        if _NUMBER_ONLY.match(other.text.strip()):
            continue
        overlap = min(line.rect.y1, other.rect.y1) - max(line.rect.y0, other.rect.y0)
        if overlap <= 0.4 * min(line.rect.height, other.rect.height):
            continue
        gap = max(other.rect.x0 - line.rect.x1, line.rect.x0 - other.rect.x1)
        if gap < 6:
            return True
    return False


def _ends_a_paragraph(block: TextBlock, line: Line, body_family: str) -> bool:
    """'A_i is' finishing a sentence: has body words and starts flush with the text."""
    body = sum(n for f, n in line.font_chars.items() if font_family(f) == body_family)
    if body == 0 or re.search(r"\(\d{1,3}[a-z]?\)\s*$", line.text):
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

    # Short fragments stacked against an equation: a lone denominator, a limit.
    in_math = {id(line) for _, line in math_lines}
    for block, line in all_lines:
        text = line.text.strip()
        if id(line) in in_math or len(text) > 6 or re.search(r"[A-Za-z]{3,}", text):
            continue
        if _NUMBER_ONLY.match(text):
            continue
        for i, (rect, members) in enumerate(regions):
            stacked = rect.horizontal_overlap(line.rect) > 0 and rect.vertical_gap(line.rect) < 3
            if stacked and _same_side(rect, line.rect, middle):
                regions[i] = (rect.union(line.rect), [*members, (block, line)])
                break

    for block, line in number_lines:
        for i, (rect, members) in enumerate(regions):
            overlap = min(rect.y1, line.rect.y1) - max(rect.y0, line.rect.y0)
            between = any(
                other is not line
                and rect.x1 < other.rect.x0 < line.rect.x0
                and min(other.rect.y1, line.rect.y1) - max(other.rect.y0, line.rect.y0) > 0
                for _, other in all_lines
            )
            if overlap > 0.3 * line.rect.height and line.rect.x0 >= rect.x1 - 1 and not between:
                regions[i] = (rect.union(line.rect), [*members, (block, line)])
                break
    return regions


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
    return rules


# --- Glyphs ---------------------------------------------------------------------------


def _page_glyphs(page: pymupdf.Page, names: FontNames, body_family: str) -> list[Item]:
    items: list[Item] = []
    for span in page.get_texttrace():
        font = span.get("font", "")
        size = float(span.get("size", 10.0))
        dx, dy = span.get("dir", (1, 0))
        if abs(dy) > 0.1 or dx < 0:
            continue
        italic = bool(_ITALIC_FONT.search(font)) or bool(span.get("flags", 0) & 2)
        math_font = bool(MATH_FONT.search(font))
        for uc, gid, origin, bbox in span["chars"]:
            if uc in (32, 160, 9):
                continue
            item = _glyph(page, names, font, size, uc, gid, origin, bbox, italic, math_font)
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

    if ch.isdigit():
        role, node = "digit", Tok("mn", ch)
    elif ch.isalpha():
        if italic or math_font:
            role, node = "letter", Tok("mi", ch)
        else:
            role, node = "roman", Tok("mi", ch)
    else:
        role, node = "sym", Tok("mo", _normal_symbol(ch))
    return Item(node=node, rect=rect, base=oy, size=size, role=role, text=ch)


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


# --- Building equations ------------------------------------------------------------------


def _build_equations(glyphs: list[Item], bars: list[Rect], body_size: float) -> list[DisplayMath]:
    glyphs, numbers = _take_numbers(glyphs)
    glyphs = _join_fences([g for g in glyphs if g.role != "fence-ext" or g.text])
    glyphs = [g for g in glyphs if g.role != "fence-ext"]
    main_size = _main_size(glyphs) or body_size
    items = _merge_tokens(glyphs)
    items = _fractions(items, bars, main_size)
    items = _limits(items)
    rows = _split_rows(items, main_size)
    if not rows:
        return []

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
        out.append(
            DisplayMath(
                rect=rect,
                mathml=to_mathml(node),
                latex=to_latex(node),
                text=to_text(node),
                spoken=to_speech(node),
                number=number,
            )
        )
    return out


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
    for row in rows:
        row.sort(key=lambda g: g.rect.x0)
        for k in range(3, min(7, len(row)) + 1):
            tail = row[-k:]
            text = "".join(g.text for g in tail)
            if not _NUMBER_ONLY.match(text):
                continue
            before = row[:-k]
            gap = tail[0].rect.x0 - (before[-1].rect.x1 if before else tail[0].rect.x0 - 99)
            if gap > 0.8 * tail[0].size or not before:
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


def _merge_tokens(glyphs: list[Item]) -> list[Item]:
    """Digits into numbers; upright letters into words ("log", "max", "comp")."""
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

    for it in out:
        if it.role == "number" and it.text.endswith("."):
            it.text = it.text[:-1]
            it.node = Tok("mn", it.text)
            out.append(Item(Tok("mo", "."), it.rect, it.base, it.size, "sym", "."))
        if it.role == "word":
            # Upright letters: a function name ("log") or a label ("comp", "EC").
            it.node = Tok("mi", it.text)
    return out


def _extend(prev: Item, g: Item, kind: str) -> None:
    prev.text += g.text
    prev.node = Tok(kind, prev.text)
    prev.rect = prev.rect.union(g.rect)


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
    ops = [it for it in items if it.role == "op" or (it.role == "word" and it.text in _LIMIT_WORDS)]
    ops.sort(key=lambda o: o.cx)
    bounds = _limit_bounds(ops, items)

    def nearest_op(it: Item) -> Item:
        for op, (lo, hi) in zip(ops, bounds, strict=True):
            if lo <= it.cx < hi:
                return op
        return min(ops, key=lambda o: abs(o.cx - it.cx))

    for op in sorted(ops, key=lambda it: it.rect.x0):
        if op not in items:
            continue
        others = [it for it in items if it is not op and it.role != "op" and nearest_op(it) is op]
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
                    and _small(it, op)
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
            if -1 < it.rect.x0 - hi < 0.5 * it.size or -1 < lo - it.rect.x1 < 0.5 * it.size:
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


def to_mathml(node, display: bool = True) -> str:
    body = (
        '<mtable columnalign="left">'
        + "".join(f"<mtr><mtd>{_ml(r)}</mtd></mtr>" for r in node)
        + "</mtable>"
        if isinstance(node, list)
        else _ml(node)
    )
    mode = ' display="block"' if display else ""
    return f'<math xmlns="{_MATHML_NS}"{mode}>{body}</math>'


def _ml(node) -> str:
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
        return f"<{node.kind}>{text}</{node.kind}>"
    if isinstance(node, Row):
        inner = "".join(_ml(n) for n in node.items)
        return inner if len(node.items) == 1 else f"<mrow>{inner}</mrow>"
    if isinstance(node, Frac):
        return f"<mfrac>{_wrap(node.num)}{_wrap(node.den)}</mfrac>"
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
    if isinstance(node, list):
        return r"\begin{aligned}" + r" \\ ".join(_tex(r) for r in node) + r"\end{aligned}"
    return _tex(node)


def _tex(node) -> str:
    if isinstance(node, Tok):
        if node.kind == "mo" and node.text == " ":
            return r"\quad "
        if node.kind == "mtext":
            return r"\text{" + node.text + "}"
        if node.kind == "mi" and len(node.text) > 1:
            return (
                ("\\" + node.text) if node.text in FUNCTION_NAMES else r"\mathrm{" + node.text + "}"
            )
        out = "".join(_LATEX.get(c, c) for c in node.text)
        if node.large and node.text in "()[]⟨⟩":
            out = (r"\left" if node.text in "([⟨" else r"\right") + out
        return out + (" " if out.startswith("\\") and out[-1].isalpha() else "")
    if isinstance(node, Row):
        return "".join(_tex(n) for n in node.items).strip()
    if isinstance(node, Frac):
        return r"\frac{" + _tex(node.num) + "}{" + _tex(node.den) + "}"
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
    if isinstance(node, list):
        return "\n".join(to_text(r) for r in node)
    if isinstance(node, Tok):
        return node.text
    if isinstance(node, Row):
        out = ""
        for n in node.items:
            piece = to_text(n)
            spaced = isinstance(n, Tok) and n.kind == "mo" and n.text in "=≤≥<>≠≈≜∈+−→⇒±×"
            out += f" {piece} " if spaced else piece
        return re.sub(r"\s+", " ", out).strip()
    if isinstance(node, Frac):
        return f"({to_text(node.num)})/({to_text(node.den)})"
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


def _say(node) -> str:
    if isinstance(node, list):
        return "; next line: ".join(_say(r) for r in node)
    if isinstance(node, Tok):
        if node.kind in ("mtext", "mn"):
            return node.text
        if node.kind == "mi" and len(node.text) > 1:
            return node.text
        return " ".join(
            _SPOKEN_EXTRA.get(c) if c in _SPOKEN_EXTRA else SYMBOLS.get(c, c) for c in node.text
        )
    if isinstance(node, Row):
        return " ".join(_say(n) for n in node.items)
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
