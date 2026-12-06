"""Stages 2-3: open the PDF, extract positioned text, find images and drawings.

Everything here is deterministic. We read what the PDF actually contains
(text with fonts and coordinates) and leave interpretation to later stages.
"""

from __future__ import annotations

import logging
import re

import pymupdf

from accesslayer.pipeline.errors import PermanentError
from accesslayer.pipeline.primitives import Line, PageContent, Rect, TextBlock, TextOrigin

log = logging.getLogger(__name__)

# Font name fragments used by TeX and common math fonts.
_MATH_FONT = re.compile(r"(CMMI|CMSY|CMEX|MSAM|MSBM|Math|Symbol|STIX|rsfs|eufm|txsy|txmi)", re.I)

# Expand ligatures (ﬁ -> fi) so screen readers pronounce words correctly;
# keep whitespace as-is; clip to the visible page.
_TEXT_FLAGS = (
    pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP | pymupdf.TEXT_ACCURATE_BBOXES
)

_SIZE_JUMP = 1.0  # points; a bigger change in font size starts a new block

MIN_TEXT_CHARS_PER_PAGE = 20


def open_pdf(data: bytes, *, max_pages: int) -> pymupdf.Document:
    """Open and sanity-check a PDF, raising user-friendly permanent errors."""
    if not data.startswith(b"%PDF-"):
        raise PermanentError(
            "This file is not a PDF. Please upload a file that ends in .pdf.", code="not_a_pdf"
        )
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # PyMuPDF raises several types for corrupt input
        raise PermanentError(
            "This PDF appears to be damaged and could not be opened. "
            "Try downloading it again or exporting a fresh copy.",
            code="corrupt_pdf",
        ) from exc

    if doc.needs_pass:
        raise PermanentError(
            "This PDF is password protected. Remove the password and upload it again.",
            code="password_protected",
        )
    if doc.page_count == 0:
        raise PermanentError("This PDF has no pages.", code="empty_pdf")
    if doc.page_count > max_pages:
        raise PermanentError(
            f"This PDF has {doc.page_count} pages; the limit is {max_pages}. "
            "Try splitting it into smaller parts.",
            code="too_many_pages",
        )
    return doc


def page_needs_ocr(page: pymupdf.Page) -> bool:
    """A page with (almost) no embedded text but visible images is probably scanned."""
    text = page.get_text("text", flags=_TEXT_FLAGS).strip()
    if len(text) >= MIN_TEXT_CHARS_PER_PAGE:
        return False
    page_area = page.rect.width * page.rect.height
    image_area = sum(Rect.from_any(info["bbox"]).area for info in page.get_image_info())
    return page_area > 0 and image_area / page_area > 0.3


def try_ocr_textpage(page: pymupdf.Page) -> pymupdf.TextPage | None:
    """Run OCR through PyMuPDF's Tesseract integration, if Tesseract is installed."""
    try:
        return page.get_textpage_ocr(flags=_TEXT_FLAGS, full=True, dpi=300)
    except Exception as exc:  # Tesseract missing, language data missing, ...
        log.info("OCR unavailable for page %s: %s", page.number + 1, exc)
        return None


def extract_page(
    page: pymupdf.Page,
    *,
    textpage: pymupdf.TextPage | None = None,
    origin: TextOrigin = "text_layer",
) -> PageContent:
    number = page.number + 1
    content = PageContent(number=number, width=page.rect.width, height=page.rect.height)

    data = page.get_text("dict", flags=_TEXT_FLAGS, textpage=textpage, sort=False)
    text_blocks = [b for b in data.get("blocks", []) if b.get("type") == 0]
    _name_extension_glyphs(page, text_blocks)
    _join_split_rows(text_blocks, page.rect.width)
    _absorb_inline_pieces(text_blocks)
    for block in text_blocks:
        if block.get("lines"):
            content.blocks.extend(_split_block(_lines_of(block), number, origin))

    content.image_rects = [
        Rect.from_any(info["bbox"])
        for info in page.get_image_info()
        if Rect.from_any(info["bbox"]).width > 1
    ]
    try:
        content.drawing_rects, content.panels = _figure_drawings(page, content.blocks)
    except Exception as exc:  # malformed drawing commands should not sink the page
        log.warning("Could not analyse drawings on page %s: %s", number, exc)
    return content


RULE_THICKNESS = 2.0
RULE_MIN_LENGTH = 100.0


def _figure_drawings(page: pymupdf.Page, blocks: list[TextBlock]) -> tuple[list[Rect], list[Rect]]:
    """Cluster vector drawings into candidate figure regions.

    Three kinds of drawing are left out first, because they are page layout
    and, if kept, glue a chart to the text around it or make text a picture:

    * long thin lines: column rules, the lines above and below an abstract;
    * invisible white boxes that layout tools draw behind text blocks;
    * the shaded or framed box behind a code listing. These are returned as
      the second list ("panels"), so the code inside can be read as code.
    """
    lines = [line for block in blocks for line in block.lines if not line.rotated]
    panels: list[Rect] = []
    drawings = []
    for d in page.get_drawings():
        rect = Rect.from_any(d["rect"])
        if _is_rule(rect) or _is_invisible(d):
            continue
        if _is_code_panel(d, rect, lines):
            panels.append(rect)
            continue
        drawings.append(d)
    if not drawings:
        return [], panels
    return [Rect.from_any(r) for r in page.cluster_drawings(drawings=drawings)], panels


def _is_code_panel(drawing: dict, rect: Rect, lines: list[Line]) -> bool:
    """A plain box (shaded or outlined) whose text is mostly monospaced."""
    if rect.width < 60 or rect.height < 8 or len(drawing.get("items", [])) > 16:
        return False
    if any(item[0] not in ("re", "l", "c", "qu") for item in drawing.get("items", [])):
        return False
    inside = [line for line in lines if rect.expand(1).contains_point(*line.rect.center)]
    mono = [line for line in inside if line.mono]
    return bool(mono) and len(mono) >= 0.6 * len(inside)


def _is_white(color) -> bool:
    return color is not None and all(c > 0.97 for c in color)


def _is_invisible(drawing: dict) -> bool:
    """White fill with no visible outline: a background, not a picture."""
    fill, stroke = drawing.get("fill"), drawing.get("color")
    return _is_white(fill) and (stroke is None or _is_white(stroke))


def _is_rule(r: Rect) -> bool:
    return (r.height < RULE_THICKNESS and r.width > RULE_MIN_LENGTH) or (
        r.width < RULE_THICKNESS and r.height > RULE_MIN_LENGTH
    )


# Font names such as "AdvTTf99636c8.B", "Times-BoldItalic" or "Arial,Bold" carry
# the style even when the PDF's font flags do not.
_BOLD_NAME = re.compile(r"(bold|black|heavy|semibold|[.,+-](B|BI|BdIt|Bd)$)", re.I)
_ITALIC_NAME = re.compile(r"(italic|oblique|[.,+-](I|BI|It|BdIt)$)", re.I)
_CAPTION_START = re.compile(r"^\s*(fig(ure)?|table|tab)\.?\s*\d", re.I)


def _lines_of(block: dict) -> list[Line]:
    lines: list[Line] = []
    for row in _rows(block.get("lines", [])):
        spans = row["spans"]
        visible = [s for s in spans if s.get("text", "").strip()]
        if not visible:
            continue
        chars = sum(len(s["text"].strip()) for s in visible)
        size_weights: dict[float, int] = {}
        font_weights: dict[str, int] = {}
        bold_chars = italic_chars = math_chars = mono_chars = 0
        for span in visible:
            n = len(span["text"].strip())
            size = round(span["size"], 1)
            size_weights[size] = size_weights.get(size, 0) + n
            font = span.get("font", "")
            font_weights[font] = font_weights.get(font, 0) + n
            flags = span.get("flags", 0)
            if flags & pymupdf.TEXT_FONT_BOLD or _BOLD_NAME.search(font):
                bold_chars += n
            if flags & pymupdf.TEXT_FONT_ITALIC or _ITALIC_NAME.search(font):
                italic_chars += n
            if _MATH_FONT.search(font):
                math_chars += n
            if is_mono_span(span):
                mono_chars += n
        main_size = max(size_weights, key=lambda k: size_weights[k])
        # The row's own size is that of its largest common type, not of its scripts.
        big = max(size_weights)
        if big - main_size > _SIZE_JUMP and size_weights[big] >= 0.25 * chars:
            main_size = big
        runs = _span_runs(spans, main_size)
        dx, dy = row["dir"]
        lines.append(
            Line(
                text="".join(text for text, _ in runs),
                rect=row["rect"],
                size=main_size,
                bold=bold_chars / chars > 0.6,
                italic=italic_chars / chars > 0.6,
                chars=chars,
                math_font_chars=math_chars,
                rotated=abs(dy) > 0.1 or dx < 0,
                font=max(font_weights, key=lambda k: font_weights[k]),
                font_chars=font_weights,
                runs=runs if any(style for _, style in runs) else [],
                mono=mono_chars / chars > 0.8,
                lead_bold=_lead_bold(spans),
            )
        )
    return lines


_MONO_NAME = re.compile(
    r"(mono|courier|consol|menlo|typewriter|inconsolata|CMTT|SFMT|lmtt|txtt|pcrr|"
    r"source ?code|fira ?code|cascadia|jetbrains|hack\b|ubuntu ?mono|andale)",
    re.I,
)


def is_mono_span(span: dict) -> bool:
    """Set in a fixed-width font, by the PDF's own flag or by the font's name."""
    return bool(span.get("flags", 0) & pymupdf.TEXT_FONT_MONOSPACED) or bool(
        _MONO_NAME.search(span.get("font", ""))
    )


def _is_bold_span(span: dict) -> bool:
    return bool(span.get("flags", 0) & pymupdf.TEXT_FONT_BOLD) or bool(
        _BOLD_NAME.search(span.get("font", ""))
    )


def _lead_bold(spans: list[dict]) -> str:
    """The bold words a line starts with, when the rest of it is not bold.

    "PharmaBoard | Go, PostgreSQL" -> "PharmaBoard"; "Languages: Python" ->
    "Languages:". Empty when the line starts in a regular weight or is bold
    throughout (that is a bold line, not a bold lead).
    """
    lead: list[str] = []
    rest = False
    for span in spans:
        text = span.get("text", "")
        if not text.strip():
            if lead:
                lead.append(" ")
            continue
        if _is_bold_span(span) and not rest:
            lead.append(text)
        else:
            rest = True
            break
    return "".join(lead).strip() if rest else ""


COLUMN_GAP = 4.0
"""In ems: a gap this wide inside one printed line separates two items."""

_TALL_FONT = re.compile(r"CMEX|Extension|-Ex\b|txex|pxex", re.I)


def _band(raw: dict) -> Rect:
    """Where a PDF line's text sits: from its baseline and size, not its box.

    A big sum or bracket (TeX's extension font) has a box far taller than the
    text, which would make the line seem to overlap the next one. The band
    uses the line's main text instead, so rows are matched by baseline.
    """
    spans = [s for s in raw.get("spans", []) if s.get("text", "").strip()]
    texty = [s for s in spans if not _TALL_FONT.search(s.get("font", ""))]
    if not texty:
        return Rect.from_any(raw["bbox"])
    # The line's full-size text sets the band, never a small script ("model" in d_model).
    top = max(s.get("size", 0) for s in texty)
    full = [s for s in texty if s.get("size", 0) >= 0.9 * top]
    main = max(full, key=lambda s: len(s["text"].strip()))
    size = main.get("size", 10.0) or 10.0
    base = main["origin"][1]
    box = Rect.from_any(raw["bbox"])
    return Rect(box.x0, base - 0.75 * size, box.x1, base + 0.25 * size)


def _name_extension_glyphs(page: pymupdf.Page, blocks: list[dict]) -> None:
    """Give TeX's big operators in running text their character ("∑", not "�").

    The PDF has no Unicode for glyphs of TeX's extension font; their names,
    read from the embedded font, say what they are.
    """
    spans = [
        s
        for b in blocks
        for line in b.get("lines", [])
        for s in line.get("spans", [])
        if "\ufffd" in s.get("text", "") and "CMEX" in s.get("font", "").upper()
    ]
    if not spans:
        return
    from accesslayer.pipeline.display_math import resolve_extension_glyphs

    glyphs = resolve_extension_glyphs(page)
    for span in spans:
        x0, y0, x1, y1 = span["bbox"]
        here = sorted(
            (x, ch)
            for font, x, y, ch in glyphs
            if font == span["font"] and x0 - 0.5 <= x <= x1 + 0.5 and y0 - 0.5 <= y <= y1 + 0.5
        )
        chars = iter(ch for _, ch in here)
        span["text"] = "".join(next(chars, "") if c == "\ufffd" else c for c in span["text"])


_SPACING_ACCENTS = {
    "¯": "\u0304",
    "˜": "\u0303",
    "ˆ": "\u0302",
    "˙": "\u0307",
    "¨": "\u0308",
    "ˇ": "\u030c",
    "˘": "\u0306",
    "´": "\u0301",
    "`": "\u0300",
}


def _place_accents(spans: list[dict]) -> list[dict]:
    """Put an accent set over a letter onto that letter ("¯v" -> "v̄").

    TeX sets the accent as its own glyph above the letter; read in order it
    would come out beside it. The letter is the one under the accent's centre.
    """
    accents = [s for s in spans if s.get("text", "").strip() in _SPACING_ACCENTS]
    if not accents:
        return spans
    out = [s for s in spans if s not in accents]
    for accent in accents:
        ax = (accent["bbox"][0] + accent["bbox"][2]) / 2
        for span in out:
            text = span.get("text", "")
            x0, _, x1, _ = span["bbox"]
            if text and x0 - 1 <= ax <= x1 + 1 and span["bbox"][3] >= accent["bbox"][3] - 1:
                k = min(len(text) - 1, max(0, int((ax - x0) / max(x1 - x0, 0.1) * len(text))))
                mark = _SPACING_ACCENTS[accent["text"].strip()]
                span = dict(span)
                span["text"] = text[: k + 1] + mark + text[k + 1 :]
                out = [
                    span if (o["bbox"] == span["bbox"] and o.get("font") == span.get("font")) else o
                    for o in out
                ]
                break
    return out


def _absorb_inline_pieces(blocks: list[dict]) -> None:
    """Put stray pieces of inline math back into their line of text.

    An inline fraction, root or sum ("α/√t", "∑ᵢ") puts small pieces just
    above or below the line, and the PDF often stores each as its own block.
    A piece with no words, sitting within the horizontal extent of a line of
    prose and within about half a line of it, belongs to that line: its spans
    join the line, in left-to-right order. Lines of displayed math are never
    targets; their pieces are handled with the equation.
    """
    prose = []
    for block in blocks:
        for line in block.get("lines", []):
            text = "".join(s.get("text", "") for s in line.get("spans", []))
            if len(re.findall(r"[A-Za-z]{3,}", text)) >= 2:
                prose.append((block, line, _band(line)))
    if not prose:
        return
    for block in blocks:
        lines = block.get("lines", [])
        text = "".join(s.get("text", "") for line in lines for s in line.get("spans", []))
        visible = re.sub(r"\s", "", text)
        if not lines or len(lines) > 2 or not 0 < len(visible) <= 8:
            continue
        if re.search(r"[A-Za-z]{3,}", text) or re.fullmatch(r"\(?\d+(\.\d+)?[a-z]?\)?", visible):
            continue  # a word, or a page or equation number: not a piece of math
        box = Rect.from_any(block["bbox"])
        cx, cy = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2
        size = max((s.get("size", 10.0) for ln in lines for s in ln["spans"]), default=10.0)
        best = None
        for target_block, line, band in prose:
            if target_block is block or not band.x0 <= cx <= band.x1:
                continue
            distance = max(band.y0 - cy, cy - band.y1, 0.0)
            if distance <= 0.6 * max(size, band.height) and (best is None or distance < best[0]):
                best = (distance, line)
        if best is None:
            continue
        line = best[1]
        for piece in lines:
            line["spans"].extend(piece["spans"])
        line["spans"].sort(key=lambda s: s["bbox"][0])
        lb = Rect.from_any(line["bbox"]).union(box)
        line["bbox"] = (lb.x0, lb.y0, lb.x1, lb.y1)
        block["lines"] = []


def _join_split_rows(blocks: list[dict], page_width: float = 0.0) -> None:
    """Put pieces of one printed line back into one block.

    Around inline math ("where z_hi = x_h,b ... follows (6)") the PDF text
    often comes out as several blocks, one per baseline change. Pieces that
    sit level with each other and touch horizontally are moved into the block
    holding the biggest piece.
    """
    entries = []
    for bi, block in enumerate(blocks):
        for line in block.get("lines", []):
            if line.get("spans") and abs(line.get("dir", (1, 0))[1]) < 0.1:
                size = max(s.get("size", 0) for s in line["spans"])
                entries.append((bi, line, _band(line), size))
    parent = list(range(len(entries)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    entries_by_y = sorted(range(len(entries)), key=lambda i: entries[i][2].y0)
    for pos, i in enumerate(entries_by_y):
        bi, _, a, size_a = entries[i]
        for j in entries_by_y[pos + 1 :]:
            bj, _, b, size_b = entries[j]
            if b.y0 > a.y1:
                break
            overlap = min(a.y1, b.y1) - max(a.y0, b.y0)
            gap = max(b.x0 - a.x1, a.x0 - b.x1)
            similar = max(size_a, size_b) < 1.8 * min(size_a, size_b)  # not a drop cap
            size = max(size_a, size_b)
            # Justified lines stretch their spaces ("where   N  =  ∑"), so a wider
            # gap still joins, unless it is the gutter between two columns.
            middle = page_width / 2
            gutter = page_width > 0 and min(a.x1, b.x1) < middle < max(a.x0, b.x0)
            close = gap < 0.6 * size or (gap < 2.0 * size and not gutter)
            if similar and overlap > 0.5 * min(a.height, b.height) and close:
                parent[find(i)] = find(j)

    groups: dict[int, list[int]] = {}
    for i in range(len(entries)):
        groups.setdefault(find(i), []).append(i)
    for members in groups.values():
        if len({entries[i][0] for i in members}) < 2:
            continue
        chars = lambda i: sum(len(s["text"]) for s in entries[i][1]["spans"])  # noqa: E731
        target = entries[max(members, key=chars)][0]
        for i in members:
            bi, line, _, _ = entries[i]
            if bi != target:
                blocks[bi]["lines"].remove(line)
                blocks[target]["lines"].append(line)
    for block in blocks:
        block["lines"].sort(key=lambda line: (line["bbox"][1], line["bbox"][0]))


def _rows(raw_lines: list[dict]) -> list[dict]:
    """Join PDF 'lines' that are one printed line.

    A subscript or superscript sits on its own baseline, so the PDF reports it
    (and the text after it) as separate lines. They overlap the main line
    vertically; consecutive lines of a paragraph do not.
    """
    rows: list[dict] = []
    for raw in raw_lines:
        # Microscopic text (hidden data such as LaTeXiT sources) is never read.
        spans = [s for s in raw.get("spans", []) if s.get("text") and s.get("size", 10) >= 1.0]
        if not spans:
            continue
        rect = Rect.from_any(raw["bbox"])
        band = _band(raw)
        direction = tuple(round(v, 2) for v in raw.get("dir", (1.0, 0.0)))
        for row in rows:
            main = row["main"]
            overlap = min(main.y1, band.y1) - max(main.y0, band.y0)
            if row["dir"] == direction and overlap > 0.5 * min(main.height, band.height):
                row["spans"].extend(spans)
                row["rect"] = row["rect"].union(rect)
                if band.height > main.height:
                    row["main"] = band
                break
        else:
            rows.append({"spans": spans, "rect": rect, "main": band, "dir": direction})
    for row in rows:
        if row["dir"][0] > 0 and abs(row["dir"][1]) < 0.1:
            row["spans"].sort(key=lambda s: s["bbox"][0])
    return rows


def _span_runs(spans: list[dict], main_size: float) -> list[tuple[str, str | None]]:
    """The row's text as runs: plain, subscript, superscript or math variable.

    Word spaces the PDF left implicit are restored: many publishers store each
    space as its own span, or position words without any space character. A
    visible gap of more than about a sixth of the font size is a word break.
    """
    on_main = [s for s in spans if abs(s.get("size", 0) - main_size) < 0.6 and s["text"].strip()]
    weights: dict[float, int] = {}
    for s in on_main:
        y = round(s.get("origin", (0, s["bbox"][3]))[1], 1)
        weights[y] = weights.get(y, 0) + len(s["text"])
    base = max(weights, key=lambda k: weights[k]) if weights else None

    runs: list[tuple[str, str | None]] = []
    previous: dict | None = None
    last = ""
    for span in _place_accents(spans):
        text = span.get("text", "")
        if not text:
            continue
        if previous is not None and last and not last[-1].isspace() and not text[0].isspace():
            gap = span["bbox"][0] - previous["bbox"][2]
            if gap > max(span.get("size", 10), 1) * COLUMN_GAP:
                # Text pushed to the far side of the line (a date or place set
                # flush right): a separate item, not the next word.
                runs.append((" · ", None))
            elif gap > max(span.get("size", 10), 1) * 0.17:
                runs.append((" ", None))
        if "ǫ" in text and re.search(r"CMMI|Math", span.get("font", ""), re.I):
            text = text.replace("ǫ", "ϵ")  # a converter slip for TeX's \\epsilon
        if "\ufffd" in text and "CMEX" in span.get("font", "").upper():
            # A big bracket or sum with no Unicode name: leave it out of the words.
            text = text.replace("\ufffd", "")
            if not text:
                continue
        style = _span_style(span, base, main_size)
        runs.append((text, style))
        last = text
        previous = span
    return runs


def _span_text(spans: list[dict]) -> str:
    """The plain text of a row of spans (see ``_span_runs``)."""
    size = max((s.get("size", 10) for s in spans), default=10)
    return "".join(text for text, _ in _span_runs(spans, size))


def _span_style(span: dict, base: float | None, main_size: float) -> str | None:
    size = span.get("size", main_size)
    if base is not None and text_is_word(span) and size < 0.9 * main_size:
        y = span.get("origin", (0, base))[1]
        if y < base - 0.12 * main_size:
            return "sup"
        if y > base + 0.08 * main_size:
            return "sub"
    if _MATH_ITALIC.search(span.get("font", "")) and span["text"].strip():
        return "var"
    return None


def text_is_word(span: dict) -> bool:
    return bool(span.get("text", "").strip())


_MATH_ITALIC = re.compile(r"(CMMI|txmi|pxmi|Math.*Italic|STIXMath)", re.I)


def _split_block(lines: list[Line], page: int, origin: TextOrigin) -> list[TextBlock]:
    """Split a PDF text block where the typography changes.

    PDF producers often put a heading and the paragraph below it into one
    block; separating them is what lets us detect the heading at all. A change
    in size or weight splits; so does italic between two bold lines (a bold
    section heading followed by a bold-italic subsection heading). Captions
    ("Fig. 1. Bold title. Regular description...") are never split.
    """
    blocks: list[TextBlock] = []
    current: list[Line] = []
    for line in lines:
        in_caption = bool(current) and _CAPTION_START.match(current[0].text) is not None
        if (
            current
            and not in_caption
            and (_style_changes(current[-1], line) or _starts_new_item(current, line))
        ):
            blocks.append(TextBlock(page=page, lines=current, origin=origin))
            current = []
        current.append(line)
    if current:
        blocks.append(TextBlock(page=page, lines=current, origin=origin))
    return blocks


_BULLET_LINE = re.compile(r"^\s*[•◦▪‣∙·●○■□➢►✓✔]\s+")
_ENDS_SENTENCE = re.compile(r"[.!?:;)\]”\"]$")


def _starts_new_item(current: list[Line], line: Line) -> bool:
    """Where a list or a new entry starts inside one PDF block.

    * code and text never share a block;
    * a bullet after lines of text starts a list ("Software Engineer" then
      "• Built ...");
    * after a list, a line back at the bullets' position ends it (the items'
      own continuation lines are indented to their text);
    * a line that starts with a bold lead ("Carmauto", "Languages:") starts a
      new entry, when the line before it ended a sentence or was itself an
      entry, or the lead is a label ending in a colon.
    """
    prev = current[-1]
    if line.mono != prev.mono:
        return True
    bullet = _BULLET_LINE.match(line.text) is not None
    in_list = _BULLET_LINE.match(current[0].text) is not None
    if bullet:
        return not in_list
    if in_list:
        return line.rect.x0 <= current[0].rect.x0 + 1.5
    lead = line.lead_bold
    if len(lead) >= 2 and not prev.mono:
        return (
            lead.endswith(":")
            or bool(prev.lead_bold)
            or _ENDS_SENTENCE.search(prev.text.strip()) is not None
        )
    return False


def _style_changes(previous: Line, line: Line) -> bool:
    return (
        abs(line.size - previous.size) > _SIZE_JUMP
        or line.bold != previous.bold
        or (line.bold and previous.bold and line.italic != previous.italic)
        or line.rotated != previous.rotated
    )
