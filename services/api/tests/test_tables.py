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


def test_a_table_without_rules_is_still_found():
    # Pages of plain prose skip the table finder; aligned columns must not.
    page = pymupdf.open().new_page()
    for r, row in enumerate(
        [["Item", "Count", "Share"], *[[f"Item {i}", str(i * 7), f"{i}%"] for i in range(1, 6)]]
    ):
        for c, value in enumerate(row):
            page.insert_text((72 + c * 130, 100 + r * 16), value, fontsize=10)
    (table,) = detect_tables(page)
    assert table.rows[0] == ["Item 1", "7", "1%"]


def test_plain_prose_is_not_searched_for_tables():
    page = pymupdf.open().new_page()
    for i in range(30):
        page.insert_text(
            (72, 80 + i * 14), "A line of ordinary prose that runs across the page.", fontsize=10
        )
    assert detect_tables(page) == []
