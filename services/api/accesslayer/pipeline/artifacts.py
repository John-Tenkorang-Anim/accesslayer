"""Remove layout artifacts that get in the way of reading.

* Page furniture: running headers, running footers and page numbers.
* Publisher cover sheets: the "downloaded from / terms of use" page that
  journal sites and archives add before or after the article.
* Drop caps: the large first letter of an article, which the PDF stores as a
  separate block ("I" + "n 1925, ...").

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
    running = [sig for sig, count in counts.items() if count >= threshold and len(pages) >= 2]
    removed = 0
    for page in pages:
        kept: list[TextBlock] = []
        for block in page.blocks:
            sig = _signature(block)
            is_furniture = _in_margin(block, page) and (
                _PAGE_NUMBER.match(block.text.strip()) is not None
                or sig in running
                # A shortened variant, such as "RESEARCH" on page 1 where the
                # other pages say "RESEARCH | RESEARCH ARTICLE".
                or (len(sig) >= 4 and any(r.startswith(sig) for r in running))
            )
            if is_furniture:
                removed += 1
            else:
                kept.append(block)
        page.blocks = kept
    return removed


_COVER_SHEET = re.compile(
    r"(use of this article is subject to the terms of service"
    r"|your use of the jstor archive"
    r"|this content downloaded from"
    r"|terms and conditions of use"
    r"|reprints-and-permissions)",
    re.I,
)
COVER_SHEET_MAX_WORDS = 600


def remove_cover_sheets(pages: list[PageContent]) -> list[int]:
    """Empty a publisher's cover sheet if it is the first or last page.

    Returns the numbers of the pages that were emptied. Run this after
    furniture removal, so a "downloaded from" footer repeated on every page is
    already gone and cannot make an ordinary page look like a cover sheet.
    """
    if len(pages) < 2:
        return []
    emptied: list[int] = []
    for page in (pages[0], pages[-1]):
        text = " ".join(b.text for b in page.blocks)
        if _COVER_SHEET.search(text) and len(text.split()) <= COVER_SHEET_MAX_WORDS:
            page.blocks = []
            page.cover_sheet = True
            emptied.append(page.number)
    return emptied


DROP_CAP_SCALE = 1.8
"""A single letter at least this many times the body size is a drop cap."""


def merge_drop_caps(pages: list[PageContent], body_size: float) -> None:
    """Put a drop cap back in front of the word it starts: "I" + "n 1925" -> "In 1925"."""
    for page in pages:
        for cap in list(page.blocks):
            letter = cap.text.strip()
            if len(letter) != 1 or not letter.isalpha() or cap.size < body_size * DROP_CAP_SCALE:
                continue
            target = _text_right_of(cap, page.blocks)
            if target is not None:
                target.lines[0].text = letter + target.lines[0].text.lstrip()
                page.blocks.remove(cap)


def _text_right_of(cap: TextBlock, blocks: list[TextBlock]) -> TextBlock | None:
    c = cap.rect
    for block in blocks:
        r = block.lines[0].rect  # later lines may wrap underneath the letter
        if (
            block is not cap
            and c.x1 - 2 <= r.x0 <= c.x1 + 2 * c.width + 6
            and abs(r.y0 - c.y0) <= c.height
            and block.text[:1].islower()
        ):
            return block
    return None


_LINE_NUMBER = re.compile(r"^\d{1,4}$")
LINE_NUMBER_MIN = 8
"""How many bare numbers stacked in one column make a column of line numbers."""


def remove_line_numbers(pages: list[PageContent]) -> int:
    """Remove manuscript line numbers ("001", "002", ...) printed down the margin.

    Review copies and preprints number every line. Read aloud, they interrupt
    every sentence. They are bare numbers stacked at the same horizontal
    position, many per page, almost always counting upwards.
    """
    removed = 0
    for page in pages:
        candidates = [
            (block, line)
            for block in page.blocks
            for line in block.lines
            if _LINE_NUMBER.match(line.text.strip())
            and (line.rect.x1 < 0.15 * page.width or line.rect.x0 > 0.85 * page.width)
        ]
        columns: dict[int, list] = {}
        for block, line in candidates:
            key = round(line.rect.x1 / 4)
            columns.setdefault(key, []).append((block, line))
        drop: set[int] = set()
        for key in list(columns):
            # Neighbouring keys are the same column (right-aligned numbers jitter a little).
            members = columns[key] + columns.get(key + 1, [])
            if len(members) < LINE_NUMBER_MIN:
                continue
            values = [int(line.text) for _, line in sorted(members, key=lambda bl: bl[1].rect.y0)]
            rising = sum(1 for a, b in zip(values, values[1:], strict=False) if b > a)
            if rising >= 0.7 * (len(values) - 1):
                drop.update(id(line) for _, line in members)
        if not drop:
            continue
        blocks = []
        for block in page.blocks:
            block.lines = [line for line in block.lines if id(line) not in drop]
            if block.lines:
                blocks.append(block)
        removed += len(drop)
        page.blocks = blocks
    return removed
