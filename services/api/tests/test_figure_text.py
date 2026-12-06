"""Words drawn into figures that are pictures, read by text recognition."""

from __future__ import annotations

import pymupdf
import pytest

from accesslayer.ir import Figure
from accesslayer.pipeline import figure_text, run
from accesslayer.pipeline.figure_text import ImageLine, ImageText, title_of
from accesslayer.pipeline.primitives import Rect
from accesslayer.pipeline.run import run_pipeline

BOX = Rect(100, 100, 500, 500)


def line(text: str, y0: float, height: float, x0: float = 120) -> ImageLine:
    return ImageLine(text=text, rect=Rect(x0, y0, x0 + 8 * len(text), y0 + height))


def test_the_title_is_the_large_line_at_the_top():
    lines = [
        line("Rainfall peaks in the wet season", 110, 14),
        line("Monthly totals, 2024", 128, 9),
        line("North", 250, 8),
        line("South", 300, 8),
        line("Source: weather service", 480, 7),
    ]
    assert title_of(lines, BOX) == "Rainfall peaks in the wet season"


def test_a_wrapped_title_is_joined_and_small_text_is_no_title():
    wrapped = [
        line("Rainfall peaks in the", 110, 14),
        line("wet season everywhere", 126, 14),
        line("North", 250, 8),
        line("South", 300, 8),
    ]
    assert title_of(wrapped, BOX) == "Rainfall peaks in the wet season everywhere"
    plain = [line("Rainfall by month", 110, 8), line("North", 250, 8), line("South", 300, 8)]
    assert title_of(plain, BOX) is None


def _picture_page() -> bytes:
    """A page with a chart saved as a picture: its words are pixels, not text."""
    art = pymupdf.open()
    canvas = art.new_page(width=300, height=200)
    canvas.draw_rect(pymupdf.Rect(40, 60, 120, 180), color=None, fill=(0.8, 0.3, 0.3))
    canvas.insert_text((20, 30), "Rainfall peaks in the wet season", fontsize=14)
    png = canvas.get_pixmap(dpi=100).tobytes("png")
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 80), "A Report on Rain", fontname="hebo", fontsize=18)
    page.insert_textbox(
        pymupdf.Rect(72, 100, 540, 160), "Rain falls mostly in the wet season. " * 4, fontsize=11
    )
    page.insert_image(pymupdf.Rect(72, 180, 472, 447), stream=png)
    page.insert_textbox(
        pymupdf.Rect(72, 470, 540, 530), "The dry months see little rain. " * 4, fontsize=11
    )
    return doc.tobytes()


def _figure(monkeypatch, found):
    monkeypatch.setattr(run, "read_image_text", lambda page, rect: found)
    doc = run_pipeline(document_id="pic", pdf_bytes=_picture_page(), filename="p.pdf", max_pages=5)
    figures = [n for n in doc.nodes if isinstance(n, Figure)]
    assert len(figures) == 1
    return doc, figures[0]


def test_words_read_from_a_picture_are_its_labels_and_name(monkeypatch):
    found = ImageText(
        lines=[line("Rainfall peaks in the wet season", 190, 14), line("North", 300, 8)],
        title="Rainfall peaks in the wet season",
    )
    _, figure = _figure(monkeypatch, found)
    assert figure.labels == ["Rainfall peaks in the wet season", "North"]
    assert figure.labels_from == "ocr"
    assert figure.title == "Rainfall peaks in the wet season"
    assert figure.caption is None  # a title read from pixels is not the document's caption


def test_without_text_recognition_the_figure_says_its_words_were_not_read(monkeypatch):
    doc, figure = _figure(monkeypatch, None)
    assert figure.labels == []
    assert figure.labels_from == "not_read"
    assert any(i.code == "figure_text_not_read" for i in doc.issues)


@pytest.mark.skipif(figure_text.engine() is None, reason="no OCR engine installed")
def test_an_installed_engine_reads_the_title_from_the_picture():
    doc = run_pipeline(document_id="pic", pdf_bytes=_picture_page(), filename="p.pdf", max_pages=5)
    figure = next(n for n in doc.nodes if isinstance(n, Figure))
    assert figure.labels_from == "ocr"
    assert "Rainfall" in " ".join(figure.labels)


def test_a_wider_line_below_the_title_is_its_subtitle():
    lines = [
        line("Rent burden falls hardest on lower-income renters", 110, 13),
        line("Renter households by household income and gross rent, 2024 and earlier", 126, 12),
        line("North", 250, 8),
        line("South", 300, 8),
    ]
    assert title_of(lines, BOX) == "Rent burden falls hardest on lower-income renters"


def test_a_photo_read_as_characters_has_no_words(monkeypatch):
    from accesslayer.pipeline import figure_text as ft

    def fake(page, rect):
        return [line(t, 120 + 10 * i, 8) for i, t in enumerate(texts)]

    monkeypatch.setattr(ft, "engine", lambda: "rapidocr")
    monkeypatch.setattr(ft, "_rapidocr", fake)
    texts = ["99222222335566000002", "8886b666L", "6", "7", "q", "Source"]
    assert ft.read_image_text(None, BOX).lines == []
    texts = ["MatMul", "SoftMax", "Scale", "Q", "K", "V", "8886b666L"]
    assert [ln.text for ln in ft.read_image_text(None, BOX).lines] == [
        "MatMul",
        "SoftMax",
        "Scale",
        "Q",
        "K",
        "V",
    ]


def test_ordinary_lines_with_numbers_are_not_noise():
    from accesslayer.pipeline.figure_text import _garbled

    assert not _garbled("Total stops in 2025, aggregated to 2 km hexagons")
    assert not _garbled("Source: ACS 5-year estimates, table B25070")
    assert _garbled("99222222335566000002") and _garbled("88 8886b666L")
