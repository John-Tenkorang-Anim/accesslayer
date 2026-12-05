"""Magazine-style journal layouts (Science, Nature, ...): see pdf_factory.journal_article."""

import pytest
from pdf_factory import ARTICLE_TITLE, WATERMARK, journal_article

from accesslayer.ir import Figure, Heading, ListBlock, Notice, Paragraph
from accesslayer.pipeline import run_pipeline
from accesslayer.pipeline.build import _split_references
from accesslayer.pipeline.extract import _BOLD_NAME, _ITALIC_NAME, _span_text


@pytest.fixture(scope="module")
def article():
    return run_pipeline(
        document_id="doc_00000000000000000002",
        pdf_bytes=journal_article(),
        filename="article.pdf",
        max_pages=10,
    )


def all_text(doc) -> str:
    parts = []
    for n in doc.nodes:
        parts += [getattr(n, "text", "") or "", getattr(n, "caption", "") or ""]
        parts += getattr(n, "items", []) or []
    return "\n".join(parts)


def test_title_and_unlabeled_abstract(article):
    assert article.title == ARTICLE_TITLE
    abstract = [n for n in article.nodes if isinstance(n, Paragraph) and n.role == "abstract"]
    assert len(abstract) == 1 and abstract[0].text.startswith("We study how false signals")
    authors = [n for n in article.nodes if isinstance(n, Paragraph) and n.role == "authors"]
    assert authors and "Jane Doe" in authors[0].text


def test_drop_cap_is_put_back(article):
    assert "In 1925, a magazine warned" in all_text(article)


def test_body_size_headings_by_weight_and_style(article):
    headings = {h.text: h.level for h in article.nodes if isinstance(h, Heading)}
    assert headings["Results"] == 2
    assert headings["Prevalence and concentration"] == 3
    assert "RESEARCH" not in headings  # page-1 variant of the running header


def test_vector_chart_is_one_figure_with_its_labels(article):
    figures = [n for n in article.nodes if isinstance(n, Figure)]
    assert len(figures) == 1
    fig = figures[0]
    assert fig.region_detected and fig.number == "1"
    assert fig.caption.startswith("Fig. 1. Daily share")  # side caption attached
    assert "6%" in fig.labels and any("August" in label for label in fig.labels)
    # Tick values never leak into the reading flow.
    paragraphs = [n.text for n in article.nodes if isinstance(n, Paragraph)]
    assert not any(t in {"0%", "2%", "4%", "6%"} or "August September" in t for t in paragraphs)


def test_watermark_footer_and_cover_sheet_removed(article):
    text = all_text(article)
    assert "Downloaded from" not in text and WATERMARK not in text
    assert "Doe et al., Journal" not in text
    assert "Terms of Service" not in text
    notices = [n for n in article.nodes if isinstance(n, Notice)]
    assert any("download page" in n.text for n in notices)


def test_numbered_references_split_into_a_list(article):
    refs = [n for n in article.nodes if isinstance(n, ListBlock) and n.role == "references"]
    assert len(refs) == 1
    assert [r.split(".")[0] for r in refs[0].items] == ["1", "2", "3", "4"]
    assert "Vol. 4. Big Book" in refs[0].items[2]


def test_split_references_prefers_label_before_next_number():
    text = "1. A. One (2001). 2. B. Two, Vol. 3. Pages (2002). 3. C. Three (2003)."
    assert _split_references(text, expected=1) == [
        "1. A. One (2001).",
        "2. B. Two, Vol. 3. Pages (2002).",
        "3. C. Three (2003).",
    ]


def span(text, x0, x1, size=8.0):
    return {"text": text, "bbox": (x0, 0, x1, 10), "size": size}


def test_span_text_keeps_space_spans_and_restores_implicit_spaces():
    assert _span_text([span("The", 0, 12), span(" ", 12, 14), span("spread", 14, 36)]) == (
        "The spread"
    )
    # No space character at all, but a visible gap: still two words.
    assert _span_text([span("fake", 0, 16), span("news", 18.5, 36)]) == "fake news"
    # Kerning-sized gaps inside a word do not add spaces.
    assert _span_text([span("Harper", 0, 24), span("’s", 24.3, 30)]) == "Harper’s"


@pytest.mark.parametrize(
    ("font", "bold", "italic"),
    [
        ("AdvTTf99636c8.B", True, False),
        ("AdvTTdbe29dfd.BI", True, True),
        ("AdvTT0b7bb6fa.I", False, True),
        ("Times-BoldItalic", True, True),
        ("AdvTTd7835f12", False, False),
    ],
)
def test_font_style_from_name(font, bold, italic):
    assert bool(_BOLD_NAME.search(font)) is bold
    assert bool(_ITALIC_NAME.search(font)) is italic


def test_vector_figure_exports_as_svg_with_real_text():
    from xml.etree import ElementTree

    import pymupdf

    from accesslayer.pipeline.figure_export import export_figure

    pdf = pymupdf.open(stream=journal_article(), filetype="pdf")
    exported = export_figure(pdf, 1, (190, 460, 560, 660))
    assert exported is not None and exported.media_type == "image/svg+xml"
    svg = exported.data.decode()
    assert "<text" in svg and "sans-serif" in svg  # labels stay text, with a fallback font
    ElementTree.fromstring(exported.data)  # well-formed XML, or browsers refuse to show it
