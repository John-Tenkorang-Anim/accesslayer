"""Figure region detection.

Figures in academic PDFs are either embedded raster images or vector drawings
(most plots made by matplotlib or TikZ are vectors). We gather both, merge
pieces that belong to the same figure (sub-plots, a legend box), and drop
regions that are really decoration, such as a shaded box behind a paragraph.

Text printed inside a figure (tick labels, legend entries) is pulled out of the
reading flow. Otherwise a screen reader would read "0.2 0.4 0.6 0.8 Epochs Loss"
as if it were a sentence. That text is kept verbatim as the figure's ``labels``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from accesslayer.pipeline.classify import is_caption_text
from accesslayer.pipeline.primitives import PageContent, Rect, TextBlock

MIN_IMAGE_SIDE = 36.0  # points (half an inch): smaller images are icons/logos
MIN_DRAWING_WIDTH = 60.0
MIN_DRAWING_HEIGHT = 40.0
MIN_PAGE_AREA_SHARE = 0.01
MERGE_DISTANCE = 24.0
"""Panels of one figure closer than this are joined (sub-figure gaps are small)."""
LABEL_REACH = 16.0
"""How far outside a plot area its tick and axis labels may sit."""
MAX_LABEL_WORDS = 15
"""Text inside a figure with more words than this is running text (a caption, a paragraph)."""


@dataclass
class FigureRegion:
    rect: Rect
    labels: list[str] = field(default_factory=list)
    label_blocks: list[TextBlock] = field(default_factory=list)
    title: str | None = None
    """A title printed inside the figure (read from a picture by OCR)."""
    labels_from: str = "text"
    """Where ``labels`` came from: "text" (the PDF's text), "ocr", or "not_read"."""


def detect_figures(
    page: PageContent, exclude: list[Rect], body_size: float | None = None
) -> list[FigureRegion]:
    """Find figure regions on a page, ignoring areas already claimed (tables)."""
    page_area = page.width * page.height
    candidates = [
        r for r in page.image_rects if r.width >= MIN_IMAGE_SIDE and r.height >= MIN_IMAGE_SIDE
    ]
    # Panels of one figure (A, B, C...) are drawn separately: join them first,
    # then judge the size of the whole.
    candidates += _merge(page.drawing_rects)
    candidates = [
        r
        for r in _merge(candidates)
        if r.width >= MIN_DRAWING_WIDTH
        and r.height >= MIN_DRAWING_HEIGHT
        and r.area >= page_area * MIN_PAGE_AREA_SHARE
        and r.overlap_ratio(page.rect) > 0.5
        and r.area < page_area * 0.95  # a full-page image is a scan or background
        and not any(r.overlap_ratio(ex) > 0.5 for ex in exclude)
    ]

    regions: list[FigureRegion] = []
    for rect in _merge([_grow_to_labels(r, page.blocks, body_size) for r in candidates]):
        trimmed = _trim_prose(rect, page.blocks)
        if trimmed is None:
            continue  # mostly running text: a shaded box behind a paragraph
        region = FigureRegion(rect=trimmed)
        zone = trimmed.expand(2)
        region.label_blocks = [
            b for b in page.blocks if zone.contains_point(*b.rect.center) and _is_label(b)
        ]
        region.labels = [b.text for b in region.label_blocks if b.text]
        regions.append(region)
    return regions


def _grow_to_labels(rect: Rect, blocks: list[TextBlock], body_size: float | None) -> Rect:
    """Extend a plot area to the tick values and axis titles printed around it.

    Only text that looks like chart text may pull the region outward: rotated,
    smaller than body text, or mostly numbers. That keeps a nearby heading or
    paragraph out of the figure.
    """
    grown = True
    while grown:
        grown = False
        reach = rect.expand(LABEL_REACH)
        for block in blocks:
            r = block.rect
            if rect.contains_point(*r.center) or not reach.intersection_area(r):
                continue
            beside = rect.horizontal_overlap(r) <= 0
            if _is_label(block) and _looks_like_chart_text(block, body_size, beside=beside):
                rect = rect.union(r)
                grown = True
    return rect


def _looks_like_chart_text(block: TextBlock, body_size: float | None, *, beside: bool) -> bool:
    text = block.text
    letters = sum(ch.isalpha() for ch in text)
    if beside and block.bold and re.search(r"[A-Za-z]{3}", text):
        return False  # a heading in the next column, not an axis title
    return (
        block.rotated
        or (body_size is not None and block.size <= body_size * 0.95)
        or letters <= len(text) / 2
    )


def _is_label(block: TextBlock) -> bool:
    """Short text inside a figure: tick values, axis titles, legend entries."""
    return not is_caption_text(block.text) and not _is_prose(block)


def _is_prose(block: TextBlock) -> bool:
    """Running text: a caption, or several lines made mostly of real words.

    A row of tick values ("1 8 15 22 29 August September") can have many
    tokens, but few of them are words.
    """
    if is_caption_text(block.text):
        return True
    if block.rotated or block.word_count <= MAX_LABEL_WORDS or len(block.lines) < 2:
        return False
    tokens = block.text.split()
    words = sum(1 for t in tokens if re.search(r"[A-Za-z]{2}", t))
    return words / len(tokens) >= 0.6


def _trim_prose(rect: Rect, blocks: list[TextBlock]) -> Rect | None:
    """Cut captions and paragraphs out of a drawing region.

    Drawing clusters often include the caption beside or below a chart (and
    the rules around it). For each block of running text inside the region we
    keep the side of it that holds the most label text. If little of the
    region survives, it was a text box, not a figure.
    """
    original = rect
    prose_lines = [line.rect for b in blocks if _is_prose(b) for line in b.lines]
    for line in sorted(prose_lines, key=lambda r: -r.width):
        if not rect.contains_point(*line.center):
            continue
        options = [
            Rect(rect.x0, rect.y0, rect.x1, line.y0),  # above the text
            Rect(rect.x0, line.y1, rect.x1, rect.y1),  # below
            Rect(rect.x0, rect.y0, line.x0, rect.y1),  # left of it
            Rect(line.x1, rect.y0, rect.x1, rect.y1),  # right of it
        ]
        options = [o for o in options if o.width > MIN_DRAWING_WIDTH / 2 and o.height > 20]
        if not options:
            return None
        rect = max(options, key=lambda o: (_label_count(o, blocks), o.area))
    if rect.area < original.area * 0.25 or _label_count(rect, blocks) == 0 and rect != original:
        return None
    return rect


def _label_count(rect: Rect, blocks: list[TextBlock]) -> int:
    return sum(1 for b in blocks if _is_label(b) and rect.contains_point(*b.rect.center))


def _merge(rects: list[Rect]) -> list[Rect]:
    """Union rectangles that overlap or nearly touch, until nothing changes."""
    merged = list(rects)
    changed = True
    while changed:
        changed = False
        out: list[Rect] = []
        for rect in merged:
            for i, existing in enumerate(out):
                if existing.expand(MERGE_DISTANCE).intersection_area(rect) > 0:
                    out[i] = existing.union(rect)
                    changed = True
                    break
            else:
                out.append(rect)
        merged = out
    return merged
