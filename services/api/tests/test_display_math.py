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


def _page_with(draw) -> bytes:
    """Body paragraphs around whatever ``draw(page, y)`` sets in the middle."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    y = 90
    for _ in range(3):
        page.insert_textbox(pymupdf.Rect(72, y, 540, y + 60), BODY, fontsize=10, fontname="tiro")
        y += 60
    y = draw(page, y + 30)
    for _ in range(3):
        page.insert_textbox(pymupdf.Rect(72, y, 540, y + 60), BODY, fontsize=10, fontname="tiro")
        y += 60
    return doc.tobytes()


def _run(pdf: bytes, n: int):
    return run_pipeline(
        document_id=f"doc_000000000000000000{n:02d}", pdf_bytes=pdf, filename="p.pdf", max_pages=5
    )


def test_number_set_below_a_wide_equation_is_its_number():
    def draw(page, base):
        page.insert_text((150, base), "Q", fontsize=10, fontname="tiit")
        page.insert_text((162, base), "=", fontsize=10, fontname="symb")
        x = 176
        for ch in "abcdefghijklmnopq":
            page.insert_text((x, base), ch, fontsize=10, fontname="tiit")
            page.insert_text((x + 6, base), "+", fontsize=10, fontname="symb")
            x += 18
        # Too wide for the number: TeX sets it on the next line, at the right margin.
        page.insert_text((520, base + 11), "(2)", fontsize=10, fontname="tiro")
        return base + 30

    doc = _run(_page_with(draw), 11)
    equations = [n for n in doc.nodes if isinstance(n, Equation)]
    assert [e.number for e in equations] == ["2"]
    assert all("(2)" not in n.text for n in doc.nodes if isinstance(n, Paragraph))


def test_math_in_a_line_of_running_text_stays_in_the_sentence():
    def draw(page, base):
        # A line of a paragraph that starts at the margin with a word, then math.
        page.insert_text((72, base), "where", fontsize=10, fontname="tiro")
        page.insert_text((104, base), "N", fontsize=10, fontname="tiit")
        page.insert_text((116, base), "=", fontsize=10, fontname="symb")
        page.insert_text((128, base), "a", fontsize=10, fontname="tiit")
        page.insert_text((138, base), "+", fontsize=10, fontname="symb")
        page.insert_text((150, base), "b", fontsize=10, fontname="tiit")
        return base + 20

    doc = _run(_page_with(draw), 12)
    assert not any(isinstance(n, Equation) for n in doc.nodes)
    assert any("where" in n.text for n in doc.nodes if isinstance(n, Paragraph))


def test_square_root_is_not_read_as_a_fraction():
    def draw(page, base):
        page.insert_text((250, base), "R", fontsize=10, fontname="tiit")
        page.insert_text((262, base), "=", fontsize=10, fontname="symb")
        # Base-14 Symbol has no Unicode √; use a bundled font that does.
        page.insert_font(fontname="F0", fontbuffer=pymupdf.Font("cjk").buffer)
        page.insert_text((274, base), "√", fontsize=10, fontname="F0")
        right = 274 + pymupdf.Font("cjk").text_length("√", fontsize=10)
        page.insert_text((right + 1, base), "x", fontsize=10, fontname="tiit")
        page.draw_line((right, base - 8), (right + 8, base - 8), width=0.4)  # the overline
        page.insert_text((520, base), "(3)", fontsize=10, fontname="tiro")
        return base + 30

    doc = _run(_page_with(draw), 13)
    (eq,) = [n for n in doc.nodes if isinstance(n, Equation)]
    assert eq.tex == r"R=\sqrt{x}"
    assert "<msqrt>" in eq.mathml and "<mfrac>" not in eq.mathml
    assert "square root of x" in eq.spoken


def test_writers_for_cases_accents_and_math_alphabets():
    from accesslayer.pipeline.display_math import (
        Accent,
        Cases,
        Row,
        Tok,
        _styled_letter,
        to_latex,
        to_mathml,
        to_speech,
        to_text,
    )

    expectation = Tok("mi", _styled_letter("E", "ABCDEF+MSBM10"))
    normal = Tok("mi", _styled_letter("N", "CMSY10"))
    bold = Tok("mi", _styled_letter("x", "CMBX10"))
    assert (expectation.text, normal.text, bold.text) == ("𝔼", "𝒩", "𝐱")
    assert to_latex(Row([expectation, normal, bold])) == r"\mathbb{E}\mathcal{N}\mathbf{x}"
    assert to_speech(Row([expectation])) == "double-struck E"

    tilde = Accent(Tok("mi", "A"), "˜")
    assert to_latex(tilde) == r"\tilde{A}"
    assert to_text(tilde) == "Ã"
    assert '<mover accent="true">' in to_mathml(tilde)

    cases = Row(
        [
            Tok("mi", "x"),
            Tok("mo", "="),
            Cases(
                [
                    [
                        Row([Tok("mn", "1"), Tok("mo", ",")]),
                        Row([Tok("mtext", "if"), Tok("mi", "a")]),
                    ],
                    [Row([Tok("mn", "0"), Tok("mo", ",")]), Row([Tok("mtext", "otherwise")])],
                ]
            ),
        ]
    )
    assert to_latex(cases) == (
        r"x=\begin{cases} 1, & \text{ if }a \\ 0, & \text{ otherwise } \end{cases}"
    )
    assert "<mtable>" in to_mathml(cases)


def test_inline_accent_joins_the_letter_beneath_it():
    from accesslayer.pipeline.extract import _place_accents

    spans = [
        {"text": "where ", "bbox": (0, 0, 30, 10), "font": "CMR10"},
        {"text": "¯", "bbox": (31, -2, 35, 4), "font": "CMR10"},
        {"text": "v", "bbox": (30.5, 0, 35.5, 10), "font": "CMMI10"},
        {"text": "(P)", "bbox": (36, 0, 50, 10), "font": "CMR10"},
    ]
    out = _place_accents(spans)
    assert "".join(s["text"] for s in out) == "where v̄(P)"


def test_extension_glyph_names_give_running_text_characters():
    from accesslayer.pipeline.display_math import extension_char

    assert extension_char("summationtext") == "∑"
    assert extension_char("parenleftbig") == "("
    assert extension_char("bracketrightBig") == "]"
    assert extension_char("parenleftex") == ""
    assert extension_char("radicalbig") == "√"


def _optimisation_problem(page, base):
    """max over x in X of f + g, subject to two numbered constraints (5a)-(5c)."""

    # The built-in Symbol font has no Unicode for ∈ ≥ ≤; a full font does.
    page.insert_font(fontname="F0", fontbuffer=pymupdf.Font("cjk").buffer)

    def put(x, y, text, font="tiit", size=10):
        page.insert_text((x, y), text, fontsize=size, fontname=font)

    put(112, base, "max", font="tiro")
    put(110, base + 8, "x", size=7)
    put(114, base + 8, "∈", font="F0", size=7)
    put(120, base + 8, "X", size=7)
    put(150, base, "f")
    put(158, base, "+", font="symb")
    put(168, base, "g")
    put(520, base, "(5a)", font="tiro")
    put(118, base + 22, "s.t.", font="tiro")
    put(150, base + 22, "x")
    put(158, base + 22, "≥", font="F0")
    put(168, base + 22, "0,", font="tiro")
    put(520, base + 22, "(5b)", font="tiro")
    # Further down, but the same column and numbering: still the same problem.
    put(150, base + 46, "g")
    put(158, base + 46, "≤", font="F0")
    put(168, base + 46, "1.", font="tiro")
    put(520, base + 46, "(5c)", font="tiro")
    return base + 70


def test_an_optimisation_problem_is_one_aligned_equation():
    doc = _run(_page_with(_optimisation_problem), 12)
    equations = [n for n in doc.nodes if isinstance(n, Equation)]
    assert len(equations) == 1
    problem = equations[0]
    assert problem.number == "5a–5c"
    assert problem.row_numbers == ["5a", "5b", "5c"]
    # A label column ("max" with its variables, "s.t.") and a content column.
    rows = problem.tex.removeprefix(r"\begin{aligned}").removesuffix(r"\end{aligned}")
    rows = rows.split(r" \\ ")
    assert rows[0].startswith(r"\max_{x\in X} & f+g")
    assert "s.t." in rows[1].split("&")[0]
    assert rows[2].split("&")[0].strip() == ""
    assert all(f"({n})" in problem.mathml for n in problem.row_numbers)
    # Nothing of it is left behind as text.
    paragraphs = [n.text for n in doc.nodes if isinstance(n, Paragraph)]
    assert not [p for p in paragraphs if p in ("max", "s.t.") or p.startswith("(5")]


def test_a_negation_slash_over_a_relation_is_one_symbol():
    from accesslayer.pipeline.display_math import Item, Rect, Tok, _negations

    def glyph(text, x0, x1):
        return Item(Tok("mo", text), Rect(x0, 0, x1, 10), 8.0, 10.0, "sym", text)

    out = _negations([glyph("∈", 10, 17), glyph("/", 12, 16), glyph("x", 20, 25)])
    assert [g.text for g in out] == ["∉", "x"]
