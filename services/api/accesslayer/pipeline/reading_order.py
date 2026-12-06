"""Stage 5: reading order via recursive XY-cut.

The raw order of text inside a PDF is whatever order the producer wrote it in,
which for multi-column papers is often interleaved:

    VISUAL PAGE              RAW PDF ORDER         WHAT WE WANT
    A1        B1             A1 B1 A2 B2 A3 B3     A1 A2 A3 B1 B2 B3
    A2        B2
    A3        B3

XY-cut recovers the order from geometry alone. It recursively splits the page
along empty "corridors":

* a vertical corridor (a column gutter) splits into left | right regions
* a horizontal corridor splits into top / bottom regions

Column splits are tried first. Trying rows first would cut straight across both
columns wherever paragraphs in the two columns happen to end at the same height,
which produces exactly the interleaving we are trying to avoid. A full-width
title or figure blocks every vertical corridor, so the algorithm falls back to a
horizontal cut there, which is what separates a title from the columns beneath.

The functions work on anything with a ``rect`` attribute, so they can be tested
without PDFs (see tests/test_reading_order.py).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, TypeVar

from accesslayer.pipeline.primitives import Rect


class HasRect(Protocol):
    @property
    def rect(self) -> Rect: ...


T = TypeVar("T", bound=HasRect)

MIN_COLUMN_GAP = 8.0
"""Minimum width (points) of an empty vertical corridor to count as a column gutter."""

MIN_ROW_GAP = 0.5
"""Minimum height (points) of an empty horizontal corridor."""


def reading_order(items: Sequence[T]) -> list[T]:
    """Return ``items`` sorted into natural reading order."""
    return _xy_cut(list(items))


def _xy_cut(items: list[T]) -> list[T]:
    if len(items) <= 1:
        return items

    columns = _split_columns(items)
    if columns is not None:
        left, right = columns
        return _xy_cut(left) + _xy_cut(right)

    rows = _split_rows(items)
    if rows is not None:
        return [item for region in _group_column_rows(rows) for item in _xy_cut(region)]

    # No corridor in either direction: top-to-bottom, then left-to-right.
    return sorted(items, key=lambda it: (round(it.rect.y0, 1), it.rect.x0))


def _gutter(items: list[T]) -> float | None:
    """x-coordinate of the widest vertical corridor, if one is wide enough."""
    spans = sorted((it.rect.x0, it.rect.x1) for it in items)
    best_gap, best_x = 0.0, None
    reach = spans[0][1]
    for x0, x1 in spans[1:]:
        gap = x0 - reach
        if gap > best_gap:
            best_gap, best_x = gap, (reach + x0) / 2
        reach = max(reach, x1)
    return best_x if best_gap >= MIN_COLUMN_GAP else None


def _split_columns(items: list[T]) -> tuple[list[T], list[T]] | None:
    """Split at the widest vertical gutter, if there is one."""
    x = _gutter(items)
    if x is None:
        return None
    left = [it for it in items if it.rect.x1 <= x]
    right = [it for it in items if it.rect.x0 >= x]
    if not left or not right or not _side_by_side(left, right):
        return None
    return left, right


def _side_by_side(left: list[T], right: list[T]) -> bool:
    """Columns overlap vertically; content that is merely indented does not."""
    top = max(min(it.rect.y0 for it in left), min(it.rect.y0 for it in right))
    bottom = min(max(it.rect.y1 for it in left), max(it.rect.y1 for it in right))
    return bottom > top


def _split_rows(items: list[T]) -> list[list[T]] | None:
    """Split into horizontal bands at every empty horizontal corridor."""
    ordered = sorted(items, key=lambda it: it.rect.y0)
    bands: list[list[T]] = [[ordered[0]]]
    reach = ordered[0].rect.y1
    for item in ordered[1:]:
        if item.rect.y0 - reach >= MIN_ROW_GAP:
            bands.append([item])
        else:
            bands[-1].append(item)
        reach = max(reach, item.rect.y1)
    return bands if len(bands) > 1 else None


def _group_column_rows(bands: list[list[T]]) -> list[list[T]]:
    """Re-join consecutive bands that belong to the same multi-column region.

    Splitting at *every* horizontal corridor also cuts through the middle of a
    two-column region wherever both columns happen to have a gap at the same
    height. Consecutive bands are put back together when

    * together they still have a vertical gutter (no item crosses it), and
    * the region so far, or the new band, has content on *both* sides of it,
      i.e. there really are columns side by side.

    The second condition stops two unrelated single lines (one indented, one
    not) from being mistaken for columns and read out of order.
    """
    groups: list[list[T]] = []
    for band in bands:
        if groups:
            current = groups[-1]
            gutter = _gutter(current + band)
            if gutter is not None and (_both_sides(current, gutter) or _both_sides(band, gutter)):
                current.extend(band)
                continue
        groups.append(list(band))

    if len(groups) == 1:  # nothing to gain; avoid recursing on the same region forever
        return bands
    return groups


def _both_sides(items: list[T], x: float) -> bool:
    return any(it.rect.x1 <= x for it in items) and any(it.rect.x0 >= x for it in items)
