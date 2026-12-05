"""Generate small, realistic test PDFs with PyMuPDF.

The built-in Helvetica font has no Greek or bullet glyphs, so fixtures use ASCII
("-" bullets, "a"/"b" instead of alpha/beta). Unicode math is covered by
tests/test_math_speech.py instead.

Generating fixtures in code (instead of committing binary PDFs) keeps tests
readable: you can see exactly what layout each test is exercising, and the
expected reading order is known by construction.
"""

from __future__ import annotations

import pymupdf

PAGE_W, PAGE_H = 612, 792  # US Letter
MARGIN = 54
GUTTER = 24
COL_W = (PAGE_W - 2 * MARGIN - GUTTER) / 2
LEFT_X = MARGIN
RIGHT_X = MARGIN + COL_W + GUTTER
BODY = 10


def _text(page: pymupdf.Page, x: float, y: float, w: float, text: str, size=BODY, bold=False):
    """Write wrapped text in a box; returns the y below it."""
    font = "hebo" if bold else "helv"
    rect = pymupdf.Rect(x, y, x + w, y + 400)
    leftover = page.insert_textbox(rect, text, fontsize=size, fontname=font)
    used = 400 - leftover if leftover >= 0 else 400
    return y + used + size * 0.8


def _furniture(page: pymupdf.Page, number: int) -> None:
    page.insert_text((MARGIN, 30), "Journal of Accessible Computing, Vol. 1", fontsize=8)
    page.insert_text((PAGE_W / 2 - 4, PAGE_H - 24), str(number), fontsize=8)


def two_column_paper() -> bytes:
    """A two-page, two-column paper with every element type the pipeline handles."""
    doc = pymupdf.open()

    # --- Page 1 -----------------------------------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    _furniture(page, 1)
    y = _text(
        page,
        MARGIN,
        60,
        PAGE_W - 2 * MARGIN,
        "Accessible Reading of Scientific Papers",
        size=20,
        bold=True,
    )
    y = _text(page, MARGIN, y + 4, PAGE_W - 2 * MARGIN, "Ada Lovelace and Alan Turing", size=11)

    top = y + 10
    ly = _text(page, LEFT_X, top, COL_W, "Abstract", size=11, bold=True)
    ly = _text(
        page,
        LEFT_X,
        ly,
        COL_W,
        "We study how students navigate papers with assistive technology. "
        "Our method recovers structure from layout alone.",
    )
    ly = _text(page, LEFT_X, ly + 6, COL_W, "1 Introduction", size=12, bold=True)
    ly = _text(
        page,
        LEFT_X,
        ly,
        COL_W,
        "Left column first paragraph explains the problem of reading order in "
        "multi-column documents and why it matters for screen",
    )
    ly = _text(page, LEFT_X, ly, COL_W, "readers that follow the raw order of the PDF file.")
    ly = _text(page, LEFT_X, ly + 6, COL_W, "2 Method", size=12, bold=True)
    ly = _text(
        page,
        LEFT_X,
        ly,
        COL_W,
        "Left column method paragraph describes the recursive XY-cut algorithm.",
    )
    ly = _text(page, LEFT_X, ly + 4, COL_W, "T = C + a N + b M          (1)")
    ly = _text(
        page,
        LEFT_X,
        ly + 4,
        COL_W,
        "- Detect columns from empty vertical corridors\n"
        "- Detect rows from empty horizontal corridors",
    )

    ry = _text(page, RIGHT_X, top, COL_W, "2.1 Tables", size=11, bold=True)
    ry = _text(
        page, RIGHT_X, ry, COL_W, "Right column paragraph introduces the results table below."
    )
    ry = _text(page, RIGHT_X, ry + 2, COL_W, "Table 1: Accuracy and latency by model.", size=9)
    # A ruled 3x3 table.
    tx, ty, cw, rh = RIGHT_X, ry + 2, COL_W / 3, 16
    cells = [["Model", "Accuracy", "Latency"], ["A", "91%", "12 ms"], ["B", "94%", "30 ms"]]
    for r, row in enumerate(cells):
        for c, value in enumerate(row):
            rect = pymupdf.Rect(tx + c * cw, ty + r * rh, tx + (c + 1) * cw, ty + (r + 1) * rh)
            page.draw_rect(rect, color=(0, 0, 0), width=0.6)
            page.insert_text((rect.x0 + 3, rect.y1 - 4), value, fontsize=9, fontname="helv")
    ry = ty + 3 * rh + 14
    ry = _text(
        page, RIGHT_X, ry, COL_W, "Right column closing paragraph discusses the results in Table 1."
    )

    # --- Page 2 -----------------------------------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    _furniture(page, 2)
    # A vector "plot" spanning the full width, with axis labels inside it.
    fig = pymupdf.Rect(MARGIN + 60, 60, PAGE_W - MARGIN - 60, 240)
    page.draw_rect(fig, color=(0, 0, 0), width=1)
    page.draw_polyline(
        [(fig.x0 + 20, fig.y1 - 20), (fig.x0 + 120, fig.y1 - 80), (fig.x1 - 20, fig.y0 + 20)],
        color=(0, 0, 1),
        width=2,
    )
    page.insert_text((fig.x0 + 4, fig.y1 - 6), "Epochs", fontsize=8)
    page.insert_text((fig.x0 + 4, fig.y0 + 12), "Loss", fontsize=8)
    _text(
        page,
        MARGIN + 60,
        248,
        PAGE_W - 2 * MARGIN - 120,
        "Figure 1: Training loss falls as epochs increase.",
        size=9,
    )

    top = 290
    ly = _text(page, LEFT_X, top, COL_W, "3 Conclusion", size=12, bold=True)
    ly = _text(page, LEFT_X, ly, COL_W, "Reading order can be recovered from geometry.")
    ry = _text(page, RIGHT_X, top, COL_W, "References", size=12, bold=True)
    ry = _text(page, RIGHT_X, ry, COL_W, "[1] A. Author. A paper about layout. 2020.")
    ry = _text(page, RIGHT_X, ry, COL_W, "[2] B. Author. Another paper about reading. 2021.")

    data = doc.tobytes()
    doc.close()
    return data


# The order a careful human reader would follow, as text snippets.
TWO_COLUMN_READING_ORDER = [
    "Ada Lovelace",
    "Abstract",
    "We study how students",
    "Introduction",
    "Left column first paragraph",
    "readers that follow the raw order",
    "Method",
    "Left column method paragraph",
    "T = C + a N",
    "Detect columns",
    "Detect rows",
    "Tables",
    "Right column paragraph introduces",
    "Table 1: Accuracy",
    "Right column closing paragraph",
    "Figure 1: Training loss",
    "Conclusion",
    "Reading order can be recovered",
    "References",
    "[1] A. Author",
    "[2] B. Author",
]


def scanned_page_pdf() -> bytes:
    """A one-page PDF whose only content is an image (like a scan)."""
    src = pymupdf.open()
    p = src.new_page(width=PAGE_W, height=PAGE_H)
    p.insert_text((72, 100), "This text is inside an image.", fontsize=14)
    pix = p.get_pixmap(dpi=50)
    src.close()

    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_image(page.rect, pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data
