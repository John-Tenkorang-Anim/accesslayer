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
    try:
        found = page.find_tables()
    except Exception as exc:  # the finder can fail on unusual drawing commands
        log.warning("Table detection failed on page %s: %s", page.number + 1, exc)
        return []

    tables: list[DetectedTable] = []
    for table in found.tables:
        cells = [[normalize_space(c or "") for c in row] for row in table.extract()]
        cells = [row for row in cells if any(row)]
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

        if len(rows) + 1 < MIN_ROWS:
            continue
        tables.append(DetectedTable(rect=Rect.from_any(table.bbox), header=header, rows=rows))
    return tables


def _is_numbered_math(cells: list[list[str]]) -> bool:
    """True if the last column holds only equation numbers: "(5a)", "(5b)", ..."""
    last = [row[-1] for row in cells if row and row[-1]]
    return len(last) >= 2 and all(_EQUATION_NUMBER.match(c) for c in last)
