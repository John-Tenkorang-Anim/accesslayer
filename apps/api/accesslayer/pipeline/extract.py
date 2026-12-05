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
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        content.blocks.extend(_split_block(_lines_of(block), number, origin))

    content.image_rects = [
        Rect.from_any(info["bbox"])
        for info in page.get_image_info()
        if Rect.from_any(info["bbox"]).width > 1
    ]
    try:
        content.drawing_rects = [Rect.from_any(r) for r in page.cluster_drawings()]
    except Exception as exc:  # malformed drawing commands should not sink the page
        log.warning("Could not analyse drawings on page %s: %s", number, exc)
    return content


def _lines_of(block: dict) -> list[Line]:
    lines: list[Line] = []
    for raw in block.get("lines", []):
        spans = [s for s in raw.get("spans", []) if s.get("text", "").strip()]
        if not spans:
            continue
        text = "".join(s["text"] for s in spans)
        chars = sum(len(s["text"].strip()) for s in spans)
        size_weights: dict[float, int] = {}
        bold_chars = math_chars = 0
        for span in spans:
            n = len(span["text"].strip())
            size_weights[round(span["size"], 1)] = size_weights.get(round(span["size"], 1), 0) + n
            font = span.get("font", "")
            if span.get("flags", 0) & pymupdf.TEXT_FONT_BOLD or re.search(
                r"bold|black|heavy|semibold", font, re.I
            ):
                bold_chars += n
            if _MATH_FONT.search(font):
                math_chars += n
        lines.append(
            Line(
                text=text,
                rect=Rect.from_any(raw["bbox"]),
                size=max(size_weights, key=lambda k: size_weights[k]),
                bold=chars > 0 and bold_chars / chars > 0.6,
                chars=chars,
                math_font_chars=math_chars,
            )
        )
    return lines


def _split_block(lines: list[Line], page: int, origin: TextOrigin) -> list[TextBlock]:
    """Split a PDF text block where the font size or boldness changes.

    PDF producers often put a heading and the paragraph below it into one
    block; separating them is what lets us detect the heading at all.
    """
    blocks: list[TextBlock] = []
    current: list[Line] = []
    for line in lines:
        if current and (
            abs(line.size - current[-1].size) > _SIZE_JUMP or line.bold != current[-1].bold
        ):
            blocks.append(TextBlock(page=page, lines=current, origin=origin))
            current = []
        current.append(line)
    if current:
        blocks.append(TextBlock(page=page, lines=current, origin=origin))
    return blocks
