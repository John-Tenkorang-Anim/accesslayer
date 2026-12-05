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

from dataclasses import dataclass, field

from accesslayer.pipeline.classify import is_caption_text
from accesslayer.pipeline.primitives import PageContent, Rect, TextBlock

MIN_IMAGE_SIDE = 36.0  # points (half an inch): smaller images are icons/logos
MIN_DRAWING_WIDTH = 60.0
MIN_DRAWING_HEIGHT = 40.0
MIN_PAGE_AREA_SHARE = 0.01
MERGE_DISTANCE = 6.0
MAX_LABEL_WORDS = 80
"""A "figure" containing more running text than this is a text box, not a figure."""


@dataclass
class FigureRegion:
    rect: Rect
    labels: list[str] = field(default_factory=list)
    label_blocks: list[TextBlock] = field(default_factory=list)


def detect_figures(page: PageContent, exclude: list[Rect]) -> list[FigureRegion]:
    """Find figure regions on a page, ignoring areas already claimed (tables)."""
    page_area = page.width * page.height
    candidates: list[Rect] = []

    for rect in page.image_rects:
        if rect.width >= MIN_IMAGE_SIDE and rect.height >= MIN_IMAGE_SIDE:
            candidates.append(rect)
    for rect in page.drawing_rects:
        if rect.width >= MIN_DRAWING_WIDTH and rect.height >= MIN_DRAWING_HEIGHT:
            candidates.append(rect)

    candidates = [
        r
        for r in candidates
        if r.area >= page_area * MIN_PAGE_AREA_SHARE
        and r.overlap_ratio(page.rect) > 0.5
        and r.area < page_area * 0.95  # a full-page image is a scan or background
        and not any(r.overlap_ratio(ex) > 0.5 for ex in exclude)
    ]

    regions = [FigureRegion(rect=r) for r in _merge(candidates)]
    for region in regions:
        zone = region.rect.expand(2)
        region.label_blocks = [
            b
            for b in page.blocks
            if zone.contains_point(*b.rect.center) and not is_caption_text(b.text)
        ]
        region.labels = [b.text for b in region.label_blocks if b.text]

    return [r for r in regions if not _is_text_box(r)]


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


def _is_text_box(region: FigureRegion) -> bool:
    words = sum(b.word_count for b in region.label_blocks)
    has_paragraph = any(len(b.lines) >= 3 and b.word_count > 25 for b in region.label_blocks)
    return words > MAX_LABEL_WORDS or has_paragraph
