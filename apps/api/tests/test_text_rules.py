"""Unit tests for the small text rules: hyphenation, spoken math, block classification."""

import pytest

from accesslayer.pipeline.classify import DocStats, classify
from accesslayer.pipeline.math_speech import speak
from accesslayer.pipeline.primitives import Line, PageContent, Rect, TextBlock, join_lines

PAGE = PageContent(number=1, width=612, height=792)
STATS = DocStats(body_size=10)


def block(*lines: str, size=10.0, bold=False, y=300.0, math_chars=0) -> TextBlock:
    return TextBlock(
        page=1,
        lines=[
            Line(
                text=t,
                rect=Rect(50, y + i * 12, 300, y + i * 12 + 10),
                size=size,
                bold=bold,
                chars=len(t),
                math_font_chars=math_chars,
            )
            for i, t in enumerate(lines)
        ],
    )


# --- Line joining -----------------------------------------------------------------


def test_join_lines_removes_end_of_line_hyphenation():
    assert join_lines(["distrib-", "uted training"]) == "distributed training"


def test_join_lines_keeps_hyphen_before_capital():
    assert join_lines(["state-of-the-art GPU-", "Based systems"]) == (
        "state-of-the-art GPU-Based systems"
    )


# --- Spoken math ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "spoken"),
    [
        ("T = C + αN + βM", "T equals C plus alpha N plus beta M"),
        ("x² ≤ y", "x squared is less than or equal to y"),
        ("x_i", "x sub i"),
        ("L = −∑ y log(p)", "L equals minus sum of y log open paren p close paren"),
        ("a^n", "a to the power n"),
    ],
)
def test_speak(text, spoken):
    assert speak(text) == spoken


# --- Classification ----------------------------------------------------------------


def test_numbered_bold_heading():
    c = classify(block("2.1 Data Parallelism", bold=True), PAGE, STATS)
    assert c.kind == "heading"
    assert (c.number, c.heading_depth, c.text) == ("2.1", 2, "Data Parallelism")


def test_large_heading_without_number():
    c = classify(block("Related Work", size=13), PAGE, STATS)
    assert c.kind == "heading" and c.number is None


def test_sentence_is_not_a_heading():
    c = classify(block("We train the model for ten epochs and report the mean."), PAGE, STATS)
    assert c.kind == "paragraph"


def test_caption_beats_heading():
    c = classify(block("Table 2: Results on the test set", bold=True), PAGE, STATS)
    assert c.kind == "caption" and c.caption_kind == "table" and c.number == "2"


def test_in_text_figure_reference_is_not_a_caption():
    c = classify(block("Figure 3 shows that loss decreases over time."), PAGE, STATS)
    assert c.kind == "paragraph"


def test_bulleted_list_drops_bullets():
    c = classify(block("• first item", "continues here", "• second item"), PAGE, STATS)
    assert c.kind == "list" and not c.ordered
    assert c.items == ["first item continues here", "second item"]


def test_enumerated_list_keeps_markers():
    c = classify(block("(a) apples", "(b) pears"), PAGE, STATS)
    assert c.kind == "list" and c.ordered and c.items == ["(a) apples", "(b) pears"]


def test_display_equation_with_number():
    c = classify(block("y = Wx + b        (3)", math_chars=8), PAGE, STATS)
    assert c.kind == "equation" and c.number == "3" and c.text == "y = Wx + b"
    assert c.confidence < 0.5  # text-layer math is always flagged as uncertain


def test_equation_number_alone():
    assert classify(block("(12)"), PAGE, STATS).kind == "equation_number"


def test_footnote_at_page_bottom():
    c = classify(block("1 Code is available online.", size=8, y=740), PAGE, STATS)
    assert c.kind == "footnote" and c.marker == "1" and c.text == "Code is available online."
