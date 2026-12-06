"""Code listings and lists of entries (a résumé, a CV), from generated PDFs."""

from __future__ import annotations

import pymupdf
import pytest

from accesslayer.ir import Code, Figure, Heading, ListBlock, Paragraph
from accesslayer.pipeline import run_pipeline
from accesslayer.pipeline.code import guess_language

W, H = 612, 792
PANEL = (0.94, 0.95, 0.96)
KEYWORD, STRING, PLAIN = (0.2, 0.3, 0.7), (0.1, 0.5, 0.3), (0.1, 0.1, 0.1)
CODE_SIZE = 9
STEP = 12.0


def _panel(page: pymupdf.Page, y0: float, lines: list[list[tuple[str, tuple]]]) -> float:
    """A shaded panel with monospaced lines, each line a list of coloured pieces."""
    y1 = y0 + 8 + STEP * len(lines)
    page.draw_rect(pymupdf.Rect(72, y0, 540, y1), color=None, fill=PANEL)
    y = y0 + 6 + CODE_SIZE
    for pieces in lines:
        x = 80.0
        for text, color in pieces:
            page.insert_text((x, y), text, fontname="cour", fontsize=CODE_SIZE, color=color)
            x += pymupdf.get_text_length(text, fontname="cour", fontsize=CODE_SIZE)
        y += STEP
    return y1


def _code(text: str) -> list[list[tuple[str, tuple]]]:
    """Colour a little R: names plain, strings green, calls blue."""
    out = []
    for line in text.split("\n"):
        if '"' in line:
            before, quoted, after = line.partition('"')
            rest, _, tail = after.partition('"')
            out.append([(before, KEYWORD), (f'"{rest}"', STRING), (tail, PLAIN)])
        else:
            out.append([(line, KEYWORD if "(" in line else PLAIN)])
    return out


NOTEBOOK_CODE_1 = """library(dplyr)

scores <- tibble(name = c("a", "b"), value = c(1, 2)) |>
  mutate(
    double = value * 2
  )"""

NOTEBOOK_CODE_2_TOP = """summary_table <- scores |>
  filter(value > 1) |>"""
NOTEBOOK_CODE_2_NEXT_PAGE = """  arrange(desc(value)) |>
  select(name, double)"""

OUTPUT = """# A tibble: 2 x 3
  name  value double
1 a         1      2"""


def notebook() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    page.insert_text((72, 80), "Homework 3 - Tidy data and the", fontname="hebo", fontsize=18)
    page.insert_text((72, 102), "grammar of graphics", fontname="hebo", fontsize=18)
    page.insert_text((72, 140), "Setup", fontname="hebo", fontsize=14)
    page.insert_text((72, 160), "Load the packages and the data:", fontname="helv", fontsize=11)
    y = _panel(page, 170, _code(NOTEBOOK_CODE_1))
    y = _panel(page, y + 14, [[(line, PLAIN)] for line in OUTPUT.split("\n")])
    page.insert_text((72, y + 24), "Exercise 1", fontname="hebo", fontsize=14)
    # A listing that runs to the bottom of the page and continues on the next.
    _panel(page, H - 80, _code(NOTEBOOK_CODE_2_TOP))
    page = doc.new_page(width=W, height=H)
    y = _panel(page, 72, _code(NOTEBOOK_CODE_2_NEXT_PAGE))
    page.insert_text(
        (72, y + 24),
        "The table keeps the rows with a value above one, largest first.",
        fontname="helv",
        fontsize=11,
    )
    data = doc.tobytes()
    doc.close()
    return data


def resume() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    page.insert_text((200, 60), "Grace Hopper", fontname="hebo", fontsize=18)
    y = 100.0

    def line(left: str, right: str = "", *, bold_lead: str = "", font: str = "helv") -> None:
        nonlocal y
        x = 40.0
        if bold_lead:
            page.insert_text((x, y), bold_lead, fontname="hebo", fontsize=10)
            x += pymupdf.get_text_length(bold_lead + " ", fontname="hebo", fontsize=10)
        if left:
            page.insert_text((x, y), left, fontname=font, fontsize=10)
        if right:
            width = pymupdf.get_text_length(right, fontname=font, fontsize=10)
            page.insert_text((570 - width, y), right, fontname=font, fontsize=10)
        y += 12

    page.insert_text((40, y), "EXPERIENCE", fontname="hebo", fontsize=12)
    y += 18
    line("", "Jun 2024 - Aug 2024", bold_lead="Acme Compilers")
    line("Software Engineering Intern", "Remote", font="heit")
    line("• Wrote the first compiler for business data processing")
    line("• Cut build times in half by caching parsed modules")
    line("", "Jan 2023 - May 2023", bold_lead="Harbor Labs")
    line("Research Assistant", "Boston, MA", font="heit")
    line("• Measured nanoseconds with lengths of wire")
    y += 8
    page.insert_text((40, y), "PROJECTS", fontname="hebo", fontsize=12)
    y += 18
    line("| Python, PostgreSQL", "example.org", bold_lead="Ledger")
    line("• Built a double-entry ledger used by a student club")
    line("| Go, SQLite", bold_lead="Beacon")
    line("• Built a health checker that agrees by quorum")
    y += 8
    page.insert_text((40, y), "SKILLS", fontname="hebo", fontsize=12)
    y += 18
    line("Python, Go, COBOL", bold_lead="Languages:")
    line("PostgreSQL, Docker, Linux", bold_lead="Tools:")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture(scope="module")
def nb():
    return run_pipeline(document_id="nb", pdf_bytes=notebook(), filename="hw.pdf", max_pages=10)


@pytest.fixture(scope="module")
def cv():
    return run_pipeline(document_id="cv", pdf_bytes=resume(), filename="cv.pdf", max_pages=10)


def test_code_is_text_not_a_figure(nb):
    assert not [n for n in nb.nodes if isinstance(n, Figure)]
    code = [n for n in nb.nodes if isinstance(n, Code)]
    assert code[0].role == "code"
    assert code[0].language == "r"
    # Exactly as typed: indentation and the blank line survive.
    assert code[0].text == NOTEBOOK_CODE_1


def test_printed_output_is_told_apart_from_code(nb):
    output = [n for n in nb.nodes if isinstance(n, Code) and n.role == "output"]
    assert [o.text for o in output] == [OUTPUT]


def test_a_listing_cut_by_a_page_break_is_one_listing(nb):
    code = [n for n in nb.nodes if isinstance(n, Code) and n.role == "code"]
    assert len(code) == 2
    assert code[1].text == f"{NOTEBOOK_CODE_2_TOP}\n{NOTEBOOK_CODE_2_NEXT_PAGE}"
    assert [s.page for s in code[1].source] == [1, 2]


def test_code_does_not_skew_what_counts_as_body_text(nb):
    # With more code than prose, prose must still read as paragraphs, not headings.
    headings = [n.text for n in nb.nodes if isinstance(n, Heading)]
    assert headings == ["Setup", "Exercise 1"]
    paragraphs = [n.text for n in nb.nodes if isinstance(n, Paragraph)]
    assert "Load the packages and the data:" in paragraphs


def test_a_title_on_two_lines_is_one_title(nb):
    assert nb.title == "Homework 3 - Tidy data and the grammar of graphics"


def test_each_entry_of_a_resume_is_its_own_section(cv):
    headings = [(n.level, n.text) for n in cv.nodes if isinstance(n, Heading)]
    assert headings == [
        (2, "EXPERIENCE"),
        (3, "Acme Compilers"),
        (3, "Harbor Labs"),
        (2, "PROJECTS"),
        (3, "Ledger"),
        (3, "Beacon"),
        (2, "SKILLS"),
    ]


def test_entry_details_and_bullets_stay_with_their_entry(cv):
    nodes = [n for n in cv.nodes if isinstance(n, Heading | Paragraph | ListBlock)]
    acme = next(i for i, n in enumerate(nodes) if getattr(n, "text", "") == "Acme Compilers")
    details, bullets = nodes[acme + 1], nodes[acme + 2]
    assert isinstance(details, Paragraph)
    assert details.text == "Jun 2024 - Aug 2024 · Software Engineering Intern · Remote"
    assert isinstance(bullets, ListBlock)
    assert bullets.items == [
        "Wrote the first compiler for business data processing",
        "Cut build times in half by caching parsed modules",
    ]
    ledger = next(i for i, n in enumerate(nodes) if getattr(n, "text", "") == "Ledger")
    assert nodes[ledger + 1].text == "Python, PostgreSQL · example.org"


def test_label_lines_are_separate_paragraphs(cv):
    paragraphs = [n.text for n in cv.nodes if isinstance(n, Paragraph)]
    assert "Languages: Python, Go, COBOL" in paragraphs
    assert "Tools: PostgreSQL, Docker, Linux" in paragraphs


@pytest.mark.parametrize(
    ("text", "language"),
    [
        ("x <- c(1, 2)\nlibrary(ggplot2)", "r"),
        ("import numpy as np\ndef f(x):\n    return x", "python"),
        ("const total = items.map((x) => x * 2);\nconsole.log(total);", "javascript"),
        ("SELECT name FROM people WHERE age > 3", "sql"),
        ("just some words", None),
    ],
)
def test_language_guess(text, language):
    assert guess_language(text) == language
