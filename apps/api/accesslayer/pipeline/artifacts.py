"""Remove page furniture: running headers, running footers and page numbers.

A sighted reader skips "Journal of Things, Vol. 3" at the top of every page
without noticing. A screen reader reads it aloud on every page, often in the
middle of a sentence that continues across the page break. Removing it is one
of the cheapest, highest-value fixes we can make.
"""

from __future__ import annotations

import re
from collections import Counter

from accesslayer.pipeline.primitives import PageContent, TextBlock

MARGIN_SHARE = 0.09
"""Blocks whose box lies entirely within this top/bottom share of the page are candidates."""

REPEAT_SHARE = 0.5
"""A candidate must appear on at least this share of pages to count as running text."""

_PAGE_NUMBER = re.compile(r"^(page\s*)?\d{1,4}(\s*(/|of)\s*\d{1,4})?$", re.I)
_DIGITS = re.compile(r"\d+")


def _in_margin(block: TextBlock, page: PageContent) -> bool:
    rect = block.rect
    return rect.y1 <= page.height * MARGIN_SHARE or rect.y0 >= page.height * (1 - MARGIN_SHARE)


def _signature(block: TextBlock) -> str:
    """Text with numbers masked, so "Page 3" and "Page 4" share a signature."""
    return _DIGITS.sub("#", block.text.lower()).strip()


def remove_page_furniture(pages: list[PageContent]) -> int:
    """Remove running headers/footers and bare page numbers in place.

    Returns the number of blocks removed.
    """
    counts: Counter[str] = Counter()
    for page in pages:
        counts.update({_signature(b) for b in page.blocks if _in_margin(b, page)})

    threshold = max(2, int(len(pages) * REPEAT_SHARE + 0.5))
    removed = 0
    for page in pages:
        kept: list[TextBlock] = []
        for block in page.blocks:
            is_furniture = _in_margin(block, page) and (
                _PAGE_NUMBER.match(block.text.strip()) is not None
                or (len(pages) >= 2 and counts[_signature(block)] >= threshold)
            )
            if is_furniture:
                removed += 1
            else:
                kept.append(block)
        page.blocks = kept
    return removed
