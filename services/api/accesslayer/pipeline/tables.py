"""Table structure recovery.

Uses PyMuPDF's table finder, which reconstructs grids from ruling lines and
text alignment. Cell values are copied exactly; nothing here (or anywhere else)
rewrites a value. When a table cannot be recovered we say so instead of
guessing (see ``Table.structure_detected``).
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from itertools import pairwise

import pymupdf

from accesslayer.pipeline.primitives import Rect, normalize_space

log = logging.getLogger(__name__)

MIN_ROWS = 2
MIN_COLS = 2

# "(12)", "(5a)", "(A.3)": an equation number.
_EQUATION_NUMBER = re.compile(r"^\((?:[A-Z]\.)?\d{1,3}(?:\.\d{1,3})?[a-z]?\)$")


@dataclass
class DetectedTable:
    rect: Rect
    header: list[str]
    rows: list[list[str]]


def detect_tables(page: pymupdf.Page) -> list[DetectedTable]:
    paths = page.get_drawings()
    if not _has_ruling(paths) and not _has_gapped_rows(page):
        # Plain prose: skip the finder, which runs a layout model on the page
        # (most of the pipeline's time on long documents).
        return []
    try:
        found = page.find_tables(paths=paths)
    except Exception as exc:  # the finder can fail on unusual drawing commands
        log.warning("Table detection failed on page %s: %s", page.number + 1, exc)
        return []

    tables: list[DetectedTable] = []
    for table in found.tables:
        extracted = [[normalize_space(c or "") for c in row] for row in table.extract()]
        kept = [i for i, row in enumerate(extracted) if any(row)]
        cells = [extracted[i] for i in kept]
        if not cells or len(cells[0]) < MIN_COLS:
            continue
        if _is_numbered_math(cells):
            continue  # rows of a display with equation numbers at the right

        header_info = table.header
        if header_info is not None and header_info.external:
            header = [normalize_space(n or "") for n in header_info.names]
            rows = cells
        else:
            header, rows = cells[0], cells[1:]

        if _rows_collapsed(rows):
            # Each row came back as one wide cell (a printed web table whose
            # rows are full-width boxes): rebuild the columns from where the
            # words sit on the page.
            body = [table.rows[i].bbox for i in kept[-len(rows) :]]
            head = table.header.bbox if header_info is not None else table.rows[kept[0]].bbox
            rebuilt = _split_by_position(page, head, body)
            if rebuilt is not None:
                header, rows = rebuilt

        if len(rows) + 1 < MIN_ROWS:
            continue
        tables.append(DetectedTable(rect=Rect.from_any(table.bbox), header=header, rows=rows))
    return tables


def _has_ruling(paths: list[dict]) -> bool:
    """True if the page draws at least two lines or boxes a table could use."""
    edges = 0
    for path in paths:
        for item in path["items"]:
            if item[0] == "l":
                edges += abs(item[1].x - item[2].x) > 10 or abs(item[1].y - item[2].y) > 10
            elif item[0] in ("re", "qu"):
                edges += 2
            if edges >= 2:
                return True
    return False


def _has_gapped_rows(page: pymupdf.Page) -> bool:
    """True if two or more rows of text have a gap several characters wide, as
    a table without rules does between its columns. Prose has none (a
    two-column page does, so it is always searched)."""
    rows: dict[int, list[tuple[float, float, float]]] = {}
    for x0, y0, x1, y1, *_ in page.get_text("words"):
        rows.setdefault(round(y1 / 3), []).append((x0, x1, y1 - y0))
    gapped = 0
    for words in rows.values():
        words.sort()
        if any(nxt[0] - cur[1] > 2.5 * cur[2] for cur, nxt in pairwise(words)):
            gapped += 1
            if gapped >= 2:
                return True
    return False


def _rows_collapsed(rows: list[list[str]]) -> bool:
    """True if every row holds all its text in the first of several cells."""
    return (
        bool(rows) and len(rows[0]) >= MIN_COLS and all(row[0] and not any(row[1:]) for row in rows)
    )


Word = tuple[float, float, float, float, str]


def _split_by_position(
    page: pymupdf.Page, header_box: tuple, row_boxes: list[tuple]
) -> tuple[list[str], list[list[str]]] | None:
    """Columns are the bands of the page that words occupy, separated by gaps
    wider than the space between words. Words are copied, never changed;
    None when the words do not fall into at least two clear columns."""
    words: list[Word] = [w[:5] for w in page.get_text("words", sort=True)]

    def inside(box: tuple) -> list[Word]:
        x0, y0, x1, y1 = box
        return [w for w in words if x0 <= (w[0] + w[2]) / 2 <= x1 and y0 <= (w[1] + w[3]) / 2 <= y1]

    head = inside(header_box)
    rows = [inside(box) for box in row_boxes]
    everything = head + [w for row in rows for w in row]
    if not everything or not all(rows):
        return None

    heights = sorted(w[3] - w[1] for w in everything)
    gap = heights[len(heights) // 2] * 0.6  # wider than a space, narrower than a column gutter
    bands: list[list[float]] = []
    for x0, _, x1, _, _ in sorted(everything, key=lambda w: w[0]):
        if bands and x0 - bands[-1][1] <= gap:
            bands[-1][1] = max(bands[-1][1], x1)
        else:
            bands.append([x0, x1])
    if len(bands) < MIN_COLS:
        return None

    def split(line: list[Word]) -> list[str]:
        out: list[list[str]] = [[] for _ in bands]
        for x0, _, x1, _, text in line:
            middle = (x0 + x1) / 2
            column = next(i for i, (a, b) in enumerate(bands) if middle <= b or i == len(bands) - 1)
            out[column].append(text)
        return [" ".join(parts) for parts in out]

    split_rows = [split(row) for row in rows]
    if sum(1 for row in split_rows if sum(1 for c in row if c) >= MIN_COLS) < len(split_rows) / 2:
        return None
    return split(head), split_rows


def _is_numbered_math(cells: list[list[str]]) -> bool:
    """True if the last column holds only equation numbers: "(5a)", "(5b)", ..."""
    last = [row[-1] for row in cells if row and row[-1]]
    return len(last) >= 2 and all(_EQUATION_NUMBER.match(c) for c in last)
