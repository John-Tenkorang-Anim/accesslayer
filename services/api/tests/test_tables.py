"""Table structure recovery on generated pages."""

import pymupdf

from accesslayer.pipeline.tables import detect_tables

HEADER = ["Name", "Cost", "Count"]
ROWS = [["Alpha", "$1,200", "3"], ["Beta, long name", "$85", "12"], ["Gamma", "$9,999", "7"]]


def printed_web_table() -> pymupdf.Page:
    """Boxed header cells and full-width row boxes, as a browser prints a
    styled table: the table finder sees each row as one wide cell."""
    doc = pymupdf.open()
    page = doc.new_page()
    columns = [(50, False), (300, True), (420, True)]  # left edge, right-aligned
    edges = [40, 280, 400, 520]

    def put(column: int, y: float, text: str) -> None:
        x, right = columns[column]
        width = pymupdf.get_text_length(text, fontsize=9)
        page.insert_text((x + 80 - width if right else x, y), text, fontsize=9)

    y = 100
    for i, name in enumerate(HEADER):
        page.draw_rect(pymupdf.Rect(edges[i], y - 13, edges[i + 1], y + 7), color=(0.8, 0.8, 0.8))
        put(i, y, name)
    for row in ROWS:
        y += 22
        page.draw_rect(pymupdf.Rect(40, y - 15, 520, y + 7), color=(0.8, 0.8, 0.8))
        for i, value in enumerate(row):
            put(i, y, value)
    return page


def test_rows_drawn_as_one_box_still_split_into_columns():
    (table,) = detect_tables(printed_web_table())
    assert table.header == HEADER
    assert table.rows == ROWS
