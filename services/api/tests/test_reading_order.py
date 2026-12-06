from dataclasses import dataclass

from accesslayer.pipeline.primitives import Rect
from accesslayer.pipeline.reading_order import reading_order


@dataclass
class Box:
    name: str
    rect: Rect


def box(name, x0, y0, x1, y1) -> Box:
    return Box(name, Rect(x0, y0, x1, y1))


def names(items) -> list[str]:
    return [b.name for b in reading_order(items)]


def test_two_columns_read_left_column_first():
    # Raw PDF order interleaves the columns: A1 B1 A2 B2 A3 B3.
    items = [
        box("A1", 50, 100, 290, 150),
        box("B1", 320, 100, 560, 150),
        box("A2", 50, 160, 290, 210),
        box("B2", 320, 160, 560, 210),
        box("A3", 50, 220, 290, 270),
        box("B3", 320, 220, 560, 270),
    ]
    assert names(items) == ["A1", "A2", "A3", "B1", "B2", "B3"]


def test_full_width_title_comes_before_columns():
    items = [
        box("B1", 320, 100, 560, 150),
        box("A1", 50, 100, 290, 150),
        box("title", 50, 40, 560, 70),
        box("A2", 50, 160, 290, 210),
        box("B2", 320, 160, 560, 210),
    ]
    assert names(items) == ["title", "A1", "A2", "B1", "B2"]


def test_full_width_figure_splits_column_regions():
    items = [
        box("A1", 50, 100, 290, 150),
        box("B1", 320, 100, 560, 150),
        box("figure", 50, 170, 560, 300),
        box("A2", 50, 320, 290, 370),
        box("B2", 320, 320, 560, 370),
    ]
    assert names(items) == ["A1", "B1", "figure", "A2", "B2"]


def test_sparse_first_row_still_joins_its_columns():
    # Short headings start each column; a narrow gutter estimate from that row
    # alone would be wrong. Regression test for interleaving on real papers.
    items = [
        box("Abstract", 50, 155, 100, 163),
        box("2.1 Tables", 318, 155, 371, 163),
        box("abstract text", 50, 182, 293, 221),
        box("right text", 318, 182, 547, 204),
        box("left more", 50, 240, 290, 300),
        box("right more", 318, 222, 550, 300),
    ]
    assert names(items) == [
        "Abstract",
        "abstract text",
        "left more",
        "2.1 Tables",
        "right text",
        "right more",
    ]


def test_single_column_lines_are_not_treated_as_columns():
    # An indented line above a flush-left line must not be read second.
    items = [box("first (indented)", 200, 100, 400, 110), box("second", 50, 130, 150, 140)]
    assert names(items) == ["first (indented)", "second"]


def test_single_item_and_empty():
    assert names([]) == []
    assert names([box("only", 0, 0, 10, 10)]) == ["only"]
