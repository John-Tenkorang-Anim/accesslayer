"""Display equations rebuilt from glyph positions, and margin line numbers."""

from __future__ import annotations

import pymupdf

from accesslayer.ir.schema import Equation, Paragraph
from accesslayer.pipeline.run import run_pipeline

BODY = (
    "The model assigns every request to one agent and the reliability of the whole "
    "workflow is the product of the success probabilities of its requests."
)


def _paper(line_numbers: bool = False) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    y = 90
    for _ in range(4):
        page.insert_textbox(pymupdf.Rect(72, y, 540, y + 60), BODY, fontsize=10, fontname="tiro")
        y += 60
    # A display equation:  P = (a_i + b) / c   (1)
    # set in Symbol/Times-Italic with a real fraction bar, like TeX output.
    base = y + 30
    page.insert_text((250, base), "P", fontsize=10, fontname="tiit")
    page.insert_text((262, base), "=", fontsize=10, fontname="symb")
    page.insert_text((280, base - 7), "a", fontsize=10, fontname="tiit")
    page.insert_text((285, base - 5.5), "i", fontsize=7, fontname="tiit")
    page.insert_text((292, base - 7), "+", fontsize=10, fontname="symb")
    page.insert_text((302, base - 7), "b", fontsize=10, fontname="tiit")
    page.draw_line((278, base - 3.5), (310, base - 3.5), width=0.4)
    page.insert_text((291, base + 7), "c", fontsize=10, fontname="tiit")
    page.insert_text((520, base), "(1)", fontsize=10, fontname="tiro")
    y = base + 30
    for _ in range(3):
        page.insert_textbox(pymupdf.Rect(72, y, 540, y + 60), BODY, fontsize=10, fontname="tiro")
        y += 60
    if line_numbers:
        for i in range(1, 30):
            page.insert_text((30, 80 + i * 20), f"{i:03d}", fontsize=8, fontname="helv")
    return doc.tobytes()


def test_display_equation_is_rebuilt_as_mathml():
    doc = run_pipeline(
        document_id="doc_00000000000000000009",
        pdf_bytes=_paper(),
        filename="paper.pdf",
        max_pages=5,
    )
    equations = [n for n in doc.nodes if isinstance(n, Equation)]
    assert len(equations) == 1
    eq = equations[0]
    assert eq.number == "1"
    assert eq.mathml and "<mfrac>" in eq.mathml and "<msub>" in eq.mathml
    assert eq.tex == r"P=\frac{a_{i}+b}{c}"
    assert "over c" in eq.spoken
    # The equation did not leak into the text, and its bar is not a figure.
    assert not any(n.type == "figure" for n in doc.nodes)
    assert all("(1)" not in n.text for n in doc.nodes if isinstance(n, Paragraph))


def test_margin_line_numbers_are_not_read():
    doc = run_pipeline(
        document_id="doc_00000000000000000010",
        pdf_bytes=_paper(line_numbers=True),
        filename="paper.pdf",
        max_pages=5,
    )
    text = " ".join(n.text for n in doc.nodes if isinstance(n, Paragraph))
    assert "001" not in text and "017" not in text
    assert any(i.code == "line_numbers_removed" for i in doc.issues)
