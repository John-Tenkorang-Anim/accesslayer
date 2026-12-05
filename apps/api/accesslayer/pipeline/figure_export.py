"""Export a figure as itself, not as a screenshot.

* Vector figures (charts drawn by matplotlib, R, Excel, TikZ...) become SVG.
  The figure keeps its shapes and its text: sharp at any zoom, and the labels
  can be selected, searched and read by assistive technology.
* Figures that are a single embedded picture (a photograph, a scanned chart)
  are returned as that original image file, at its full resolution.

Only when neither applies (e.g. a region mixing many images and drawings that
cannot be cut out cleanly) does the caller fall back to a rendered image.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pymupdf

PADDING = 4.0
"""Points of margin around the figure, so strokes on the edge are not clipped."""
IMAGE_COVERAGE = 0.85
"""An embedded image covering this share of the region *is* the figure."""
MAX_SVG_BYTES = 8 * 1024 * 1024
EXPORT_VERSION = 2
"""Bump when the export changes, so figures cached by an older version are redone."""


@dataclass(frozen=True)
class ExportedFigure:
    data: bytes
    media_type: str


def export_figure(
    pdf: pymupdf.Document, page_number: int, bbox: tuple[float, ...]
) -> ExportedFigure | None:
    page = pdf[page_number - 1]
    region = (pymupdf.Rect(bbox) + (-PADDING, -PADDING, PADDING, PADDING)) & page.rect
    if region.is_empty:
        return None
    return _embedded_image(pdf, page, region) or _vector_svg(pdf, page, region)


def _embedded_image(
    pdf: pymupdf.Document, page: pymupdf.Page, region: pymupdf.Rect
) -> ExportedFigure | None:
    for info in page.get_image_info(xrefs=True):
        xref = info.get("xref") or 0
        rect = pymupdf.Rect(info["bbox"]) & region
        if xref <= 0 or rect.is_empty or rect.get_area() < region.get_area() * IMAGE_COVERAGE:
            continue
        image = pdf.extract_image(xref)
        if image and image.get("ext") in {"png", "jpeg", "jpg", "jpx", "webp"}:
            media = "image/jpeg" if image["ext"] in {"jpeg", "jpg"} else f"image/{image['ext']}"
            if image["ext"] == "jpx":  # JPEG 2000 is not shown by most browsers
                return None
            return ExportedFigure(image["image"], media)
    return None


def _vector_svg(
    pdf: pymupdf.Document, page: pymupdf.Page, region: pymupdf.Rect
) -> ExportedFigure | None:
    """Place just the figure's region on a new page and export that page as SVG."""
    out = pymupdf.open()
    try:
        target = out.new_page(width=region.width, height=region.height)
        target.show_pdf_page(target.rect, pdf, page.number, clip=region)
        svg = _with_font_fallbacks(target.get_svg_image(text_as_path=False)).encode("utf-8")
    finally:
        out.close()
    if len(svg) > MAX_SVG_BYTES:
        return None
    return ExportedFigure(svg, "image/svg+xml")


_TEXT_TAG = re.compile(r"<(text|tspan)\b[^>]*>")
_FONT_FAMILY = re.compile(r'font-family="([^"]*)"')


def _with_font_fallbacks(svg: str) -> str:
    """PDF fonts are not available in the browser; fall back to similar system fonts.

    Text stays real text (selectable, searchable); only its typeface may differ
    slightly from the PDF. Each tag is edited on its own, so an attribute is
    never added twice (that would make the SVG invalid XML).
    """

    def fix_tag(tag: re.Match[str]) -> str:
        text = tag[0]
        family = _FONT_FAMILY.search(text)
        if family is None:
            return text
        name = family[1]
        serif = re.search(r"times|serif|roman|minion|georgia|cmr|tiro", name, re.I)
        fallback = (
            "Georgia, 'Times New Roman', serif"
            if serif
            else ("-apple-system, 'Helvetica Neue', Arial, sans-serif")
        )
        text = text.replace(family[0], f'font-family="{name}, {fallback}"', 1)
        bold = re.search(r"bold|\.B(I)?$|black|heavy", name, re.I)
        if bold and "font-weight=" not in text:
            text = text.replace("font-family=", 'font-weight="bold" font-family=', 1)
        return text

    return _TEXT_TAG.sub(fix_tag, svg)
