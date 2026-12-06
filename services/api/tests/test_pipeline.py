"""End-to-end pipeline tests on generated PDFs."""

import pymupdf
import pytest
from pdf_factory import TWO_COLUMN_READING_ORDER, scanned_page_pdf, two_column_paper

from accesslayer.evaluation.metrics import heading_score, reading_order_score
from accesslayer.ir import Equation, Figure, Heading, ListBlock, Notice, PageMarker, Table
from accesslayer.ir.validate import IRIntegrityError, validate
from accesslayer.pipeline import run_pipeline
from accesslayer.pipeline.errors import PermanentError


@pytest.fixture(scope="module")
def paper():
    return run_pipeline(
        document_id="doc_test", pdf_bytes=two_column_paper(), filename="paper.pdf", max_pages=50
    )


def nodes_of(doc, kind):
    return [n for n in doc.nodes if isinstance(n, kind)]


def test_reading_order_matches_human_order(paper):
    score = reading_order_score(TWO_COLUMN_READING_ORDER, paper)
    assert score.recall == 1.0
    assert score.pairwise_accuracy == 1.0


def test_title_and_headings(paper):
    assert paper.title == "Accessible Reading of Scientific Papers"
    score = heading_score(
        [
            {"text": "Abstract", "level": 2},
            {"text": "Introduction", "level": 2},
            {"text": "Method", "level": 2},
            {"text": "Tables", "level": 3},
            {"text": "Conclusion", "level": 2},
            {"text": "References", "level": 2},
        ],
        paper,
    )
    assert score.f1 == 1.0 and score.level_accuracy == 1.0


def test_running_headers_and_page_numbers_removed(paper):
    texts = " ".join(getattr(n, "text", "") for n in paper.nodes)
    assert "Journal of Accessible Computing" not in texts
    assert any(i.code == "furniture_removed" for i in paper.issues)


def test_paragraph_split_across_lines_is_joined(paper):
    joined = [
        n for n in paper.nodes if "why it matters for screen readers" in getattr(n, "text", "")
    ]
    assert len(joined) == 1


def test_table_values_are_preserved_exactly(paper):
    (table,) = nodes_of(paper, Table)
    assert table.caption == "Table 1: Accuracy and latency by model."
    assert table.header == ["Model", "Accuracy", "Latency"]
    assert table.rows == [["A", "91%", "12 ms"], ["B", "94%", "30 ms"]]


def test_figure_has_caption_and_labels_out_of_text_flow(paper):
    (figure,) = nodes_of(paper, Figure)
    assert figure.number == "1" and figure.caption.startswith("Figure 1:")
    assert set(figure.labels) == {"Epochs", "Loss"}
    paragraphs = [getattr(n, "text", "") for n in paper.nodes if n.type == "paragraph"]
    assert "Epochs" not in paragraphs


def test_equation_has_number_and_spoken_form(paper):
    (eq,) = nodes_of(paper, Equation)
    assert (eq.number, eq.text) == ("1", "T = C + a N + b M")
    assert eq.spoken == "T equals C plus a N plus b M"


def test_lists_and_references(paper):
    lists = nodes_of(paper, ListBlock)
    body = next(lst for lst in lists if lst.role == "body")
    refs = next(lst for lst in lists if lst.role == "references")
    assert body.items == [
        "Detect columns from empty vertical corridors",
        "Detect rows from empty horizontal corridors",
    ]
    assert [r[:3] for r in refs.items] == ["[1]", "[2]"]


def test_every_node_has_provenance(paper):
    assert all(n.source for n in paper.nodes)
    assert [m.page for m in nodes_of(paper, PageMarker)] == [1, 2]


def test_abstract_and_authors_roles(paper):
    roles = {n.role for n in paper.nodes if n.type == "paragraph"}
    assert {"abstract", "authors"} <= roles


def test_scanned_page_without_ocr_says_so():
    doc = run_pipeline(
        document_id="doc_scan", pdf_bytes=scanned_page_pdf(), filename="scan.pdf", max_pages=5
    )
    assert doc.source_kind == "scanned"
    notices = nodes_of(doc, Notice)
    assert notices and "scanned" in notices[0].text
    assert any(i.code == "no_headings" for i in doc.issues)


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"hello", "not_a_pdf"),
        (b"%PDF-1.7 this is not really a pdf", "corrupt_pdf"),
    ],
)
def test_bad_files_fail_permanently(data, code):
    with pytest.raises(PermanentError) as info:
        run_pipeline(document_id="doc_bad", pdf_bytes=data, filename="x.pdf", max_pages=5)
    assert info.value.code == code and not info.value.retryable


def test_password_protected_pdf():
    doc = pymupdf.open()
    doc.new_page()
    data = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="o")
    with pytest.raises(PermanentError) as info:
        run_pipeline(document_id="doc_pw", pdf_bytes=data, filename="x.pdf", max_pages=5)
    assert info.value.code == "password_protected"


def test_too_many_pages():
    with pytest.raises(PermanentError) as info:
        run_pipeline(document_id="d", pdf_bytes=two_column_paper(), filename="x.pdf", max_pages=1)
    assert info.value.code == "too_many_pages"


def test_validator_rejects_duplicate_ids(paper):
    broken = paper.model_copy(update={"nodes": [paper.nodes[0], paper.nodes[0]]})
    with pytest.raises(IRIntegrityError):
        validate(broken)


def test_heading_levels_never_skip(paper):
    previous = 1
    for heading in nodes_of(paper, Heading):
        assert heading.level <= previous + 1
        previous = heading.level


def _stacked_figures_pdf() -> bytes:
    """Two charts in one column, each captioned below, the first with a legend
    under its plot. The first caption is nearer the second chart's top than its
    own chart; it must still go with its own."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    x0, x1 = 60, 290
    page.insert_text((x0, 50), "Results", fontsize=12, fontname="hebo")

    def chart(top: float, bottom: float) -> None:
        page.draw_rect(pymupdf.Rect(x0 + 20, top, x1, bottom), color=(0, 0, 0))
        for i in range(6):
            y = bottom - (i + 1) * (bottom - top) / 7
            page.draw_line((x0 + 30 + i * 35, bottom - 5), (x0 + 60 + i * 35, y), color=(0, 0, 1))
            page.insert_text((x0, bottom - i * 18), f"0.{i}", fontsize=6)

    chart(70, 180)
    for i, name in enumerate(["Ours", "Baseline", "Greedy"]):  # legend, 30pt under the plot
        page.draw_line((x0 + 20 + i * 70, 213), (x0 + 30 + i * 70, 213), color=(1, 0, 0))
        page.insert_text((x0 + 34 + i * 70, 216), name, fontsize=7)
    page.insert_text((x0, 250), "Fig. 1. Accuracy against the budget for each method.", fontsize=8)
    chart(254, 380)
    page.insert_text((x0, 400), "Fig. 2. Cost against the budget for each method.", fontsize=8)
    for k in range(6):
        page.insert_text(
            (x0, 440 + 12 * k), "The results show that the method works well here.", fontsize=10
        )
    data = doc.tobytes()
    doc.close()
    return data


def test_stacked_figures_keep_their_own_captions_and_legend():
    doc = run_pipeline(
        document_id="s", pdf_bytes=_stacked_figures_pdf(), filename="s.pdf", max_pages=5
    )
    figures = nodes_of(doc, Figure)
    assert [f.number for f in figures] == ["1", "2"]
    assert all(f.region_detected for f in figures)
    assert figures[0].caption.startswith("Fig. 1. Accuracy")
    assert "Baseline" in " ".join(figures[0].labels)
    flow = " ".join(n.text for n in doc.nodes if n.type in ("paragraph", "heading"))
    assert "Baseline" not in flow


def _references_at_page_foot_pdf() -> bytes:
    """A two-column paper whose reference list starts near the foot of a page
    (small type there reads like footnotes), runs into the next column, then
    onto the next page, with one entry split across the column break."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    for k in range(40):
        page.insert_text(
            (50, 60 + 13 * k), "Body text that explains the method clearly.", fontsize=10
        )
    page.insert_text((50, 625), "REFERENCES", fontsize=10, fontname="hebo")
    page.insert_text((50, 650), '[1] A. Author, "On reading order," J. Doc., 2020.', fontsize=8)
    page.insert_text((50, 664), '[2] B. Author, "Tables in PDF files," Proc. DocEng,', fontsize=8)
    page.insert_text((320, 60), "pp. 1-9, 2021.", fontsize=8)
    page.insert_text((320, 74), '[3] C. Author, "Equations as MathML," 2022.', fontsize=8)
    page = doc.new_page(width=612, height=792)
    page.insert_text((50, 60), '[4] D. Author, "Captions and figures," 2023.', fontsize=8)
    data = doc.tobytes()
    doc.close()
    return data


def test_references_read_as_footnotes_become_one_ordered_list():
    doc = run_pipeline(
        document_id="r", pdf_bytes=_references_at_page_foot_pdf(), filename="r.pdf", max_pages=5
    )
    lists = [n for n in doc.nodes if isinstance(n, ListBlock) and n.role == "references"]
    assert len(lists) == 1
    items = lists[0].items
    assert [i[:3] for i in items] == ["[1]", "[2]", "[3]", "[4]"]
    assert items[1].endswith("pp. 1-9, 2021.")
    assert not [n for n in doc.nodes if n.type == "footnote"]


def _drop_cap_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((50, 60), "1 Introduction", fontsize=12, fontname="hebo")
    page.insert_text((50, 100), "D", fontsize=30)
    page.insert_text((80, 84), "RIVEN by large models, agents now plan their work.", fontsize=10)
    page.insert_text((80, 97), "They run in loops of perception and action.", fontsize=10)
    for k in range(20):
        page.insert_text((50, 130 + 13 * k), "More body text about the method here.", fontsize=10)
    data = doc.tobytes()
    doc.close()
    return data


def test_a_drop_cap_is_joined_to_its_word():
    doc = run_pipeline(document_id="d", pdf_bytes=_drop_cap_pdf(), filename="d.pdf", max_pages=5)
    texts = [n.text for n in doc.nodes if n.type == "paragraph"]
    assert "D" not in texts
    assert any(t.startswith("DRIVEN by large models") for t in texts), texts
