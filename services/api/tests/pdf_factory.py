"""Generate small, realistic test PDFs with PyMuPDF.

The built-in Helvetica font has no Greek or bullet glyphs, so fixtures use ASCII
("-" bullets, "a"/"b" instead of alpha/beta). Unicode math is covered by
tests/test_math_speech.py instead.

Generating fixtures in code (instead of committing binary PDFs) keeps tests
readable: you can see exactly what layout each test is exercising, and the
expected reading order is known by construction.
"""

from __future__ import annotations

import pymupdf

PAGE_W, PAGE_H = 612, 792  # US Letter
MARGIN = 54
GUTTER = 24
COL_W = (PAGE_W - 2 * MARGIN - GUTTER) / 2
LEFT_X = MARGIN
RIGHT_X = MARGIN + COL_W + GUTTER
BODY = 10


def _text(page: pymupdf.Page, x: float, y: float, w: float, text: str, size=BODY, bold=False):
    """Write wrapped text in a box; returns the y below it."""
    font = "hebo" if bold else "helv"
    rect = pymupdf.Rect(x, y, x + w, y + 400)
    leftover = page.insert_textbox(rect, text, fontsize=size, fontname=font)
    used = 400 - leftover if leftover >= 0 else 400
    return y + used + size * 0.8


def _furniture(page: pymupdf.Page, number: int) -> None:
    page.insert_text((MARGIN, 30), "Journal of Accessible Computing, Vol. 1", fontsize=8)
    page.insert_text((PAGE_W / 2 - 4, PAGE_H - 24), str(number), fontsize=8)


def two_column_paper() -> bytes:
    """A two-page, two-column paper with every element type the pipeline handles."""
    doc = pymupdf.open()

    # --- Page 1 -----------------------------------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    _furniture(page, 1)
    y = _text(
        page,
        MARGIN,
        60,
        PAGE_W - 2 * MARGIN,
        "Accessible Reading of Scientific Papers",
        size=20,
        bold=True,
    )
    y = _text(page, MARGIN, y + 4, PAGE_W - 2 * MARGIN, "Ada Lovelace and Alan Turing", size=11)

    top = y + 10
    ly = _text(page, LEFT_X, top, COL_W, "Abstract", size=11, bold=True)
    ly = _text(
        page,
        LEFT_X,
        ly,
        COL_W,
        "We study how students navigate papers with assistive technology. "
        "Our method recovers structure from layout alone.",
    )
    ly = _text(page, LEFT_X, ly + 6, COL_W, "1 Introduction", size=12, bold=True)
    ly = _text(
        page,
        LEFT_X,
        ly,
        COL_W,
        "Left column first paragraph explains the problem of reading order in "
        "multi-column documents and why it matters for screen",
    )
    ly = _text(page, LEFT_X, ly, COL_W, "readers that follow the raw order of the PDF file [1].")
    ly = _text(page, LEFT_X, ly + 6, COL_W, "2 Method", size=12, bold=True)
    ly = _text(
        page,
        LEFT_X,
        ly,
        COL_W,
        "Left column method paragraph describes the recursive XY-cut algorithm.",
    )
    ly = _text(page, LEFT_X, ly + 4, COL_W, "T = C + a N + b M          (1)")
    ly = _text(
        page,
        LEFT_X,
        ly + 4,
        COL_W,
        "- Detect columns from empty vertical corridors\n"
        "- Detect rows from empty horizontal corridors",
    )

    ry = _text(page, RIGHT_X, top, COL_W, "2.1 Tables", size=11, bold=True)
    ry = _text(
        page, RIGHT_X, ry, COL_W, "Right column paragraph introduces the results table below."
    )
    ry = _text(page, RIGHT_X, ry + 2, COL_W, "Table 1: Accuracy and latency by model.", size=9)
    # A ruled 3x3 table.
    tx, ty, cw, rh = RIGHT_X, ry + 2, COL_W / 3, 16
    cells = [["Model", "Accuracy", "Latency"], ["A", "91%", "12 ms"], ["B", "94%", "30 ms"]]
    for r, row in enumerate(cells):
        for c, value in enumerate(row):
            rect = pymupdf.Rect(tx + c * cw, ty + r * rh, tx + (c + 1) * cw, ty + (r + 1) * rh)
            page.draw_rect(rect, color=(0, 0, 0), width=0.6)
            page.insert_text((rect.x0 + 3, rect.y1 - 4), value, fontsize=9, fontname="helv")
    ry = ty + 3 * rh + 14
    ry = _text(
        page, RIGHT_X, ry, COL_W, "Right column closing paragraph discusses the results in Table 1."
    )

    # --- Page 2 -----------------------------------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    _furniture(page, 2)
    # A vector "plot" spanning the full width, with axis labels inside it.
    fig = pymupdf.Rect(MARGIN + 60, 60, PAGE_W - MARGIN - 60, 240)
    page.draw_rect(fig, color=(0, 0, 0), width=1)
    page.draw_polyline(
        [(fig.x0 + 20, fig.y1 - 20), (fig.x0 + 120, fig.y1 - 80), (fig.x1 - 20, fig.y0 + 20)],
        color=(0, 0, 1),
        width=2,
    )
    page.insert_text((fig.x0 + 4, fig.y1 - 6), "Epochs", fontsize=8)
    page.insert_text((fig.x0 + 4, fig.y0 + 12), "Loss", fontsize=8)
    _text(
        page,
        MARGIN + 60,
        248,
        PAGE_W - 2 * MARGIN - 120,
        "Figure 1: Training loss falls as epochs increase.",
        size=9,
    )

    top = 290
    ly = _text(page, LEFT_X, top, COL_W, "3 Conclusion", size=12, bold=True)
    ly = _text(page, LEFT_X, ly, COL_W, "Reading order can be recovered from geometry.")
    ry = _text(page, RIGHT_X, top, COL_W, "References", size=12, bold=True)
    ry = _text(page, RIGHT_X, ry, COL_W, "[1] A. Author. A paper about layout. 2020.")
    ry = _text(page, RIGHT_X, ry, COL_W, "[2] B. Author. Another paper about reading. 2021.")

    data = doc.tobytes()
    doc.close()
    return data


# The order a careful human reader would follow, as text snippets.
TWO_COLUMN_READING_ORDER = [
    "Ada Lovelace",
    "Abstract",
    "We study how students",
    "Introduction",
    "Left column first paragraph",
    "readers that follow the raw order",
    "Method",
    "Left column method paragraph",
    "T = C + a N",
    "Detect columns",
    "Detect rows",
    "Tables",
    "Right column paragraph introduces",
    "Table 1: Accuracy",
    "Right column closing paragraph",
    "Figure 1: Training loss",
    "Conclusion",
    "Reading order can be recovered",
    "References",
    "[1] A. Author",
    "[2] B. Author",
]


def scanned_page_pdf() -> bytes:
    """A one-page PDF whose only content is an image (like a scan)."""
    src = pymupdf.open()
    p = src.new_page(width=PAGE_W, height=PAGE_H)
    p.insert_text((72, 100), "This text is inside an image.", fontsize=14)
    pix = p.get_pixmap(dpi=50)
    src.close()

    doc = pymupdf.open()
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_image(page.rect, pixmap=pix)
    data = doc.tobytes()
    doc.close()
    return data


# --- A magazine-style journal article ---------------------------------------------
#
# Reproduces the layout habits of journals such as Science or Nature that broke
# the first version of the pipeline: an unlabeled abstract in another typeface,
# a drop cap, bold / bold-italic section headings at body size, a vector chart
# with tick labels and a caption beside it, invisible white boxes behind text,
# a sideways "Downloaded from" watermark, "1." numbered references and a
# publisher cover sheet at the end.

ARTICLE_TITLE = "Fake signals in a small network"
WATERMARK = "Downloaded from journals.example.org on May 1, 2020"


def _watermark(page: pymupdf.Page) -> None:
    page.insert_text((PAGE_W - 20, 600), WATERMARK, fontsize=8, rotate=90)


def _footer(page: pymupdf.Page, number: int) -> None:
    page.insert_text(
        (MARGIN, PAGE_H - 24), f"Doe et al., Journal 3, 1-9 (2020)  {number} of 3", fontsize=7
    )


def journal_article() -> bytes:
    doc = pymupdf.open()
    full = PAGE_W - 2 * MARGIN

    # --- Page 1 -----------------------------------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_text((MARGIN, 30), "RESEARCH", fontsize=8, fontname="hebo")
    _footer(page, 1)
    _watermark(page)
    # An invisible white box behind the title block, as layout tools draw.
    page.draw_rect(pymupdf.Rect(MARGIN, 50, PAGE_W - MARGIN, 200), color=None, fill=(1, 1, 1))

    y = _text(page, MARGIN, 56, full, ARTICLE_TITLE, size=20, bold=True)
    y = _text(page, MARGIN, y, full, "Jane Doe, Ravi Patel, Mei Chen", size=9, bold=True)
    abstract = (
        "We study how false signals travel through a small network of observers. Most "
        "exposure came from a handful of sources, and a small share of observers accounted "
        "for most of the sharing. Observers who were older and more engaged saw more false "
        "signals, but mainstream sources still dominated what everyone saw overall."
    )
    y = _text(page, MARGIN, y + 4, full, abstract, size=9, bold=False) + 6
    # The body uses a serif typeface; the abstract above is sans-serif.

    page.insert_text((MARGIN, y + 30), "I", fontsize=40, fontname="tiro")
    y = _text(
        page,
        MARGIN + 18,
        y,
        full - 18,
        "n 1925, a magazine warned that new technology made it hard to tell rumor from fact. "
        "A century later the same worry is back, and we measure it directly in this study of "
        "observers and the sources they follow over several months.",
        size=BODY,
    )
    page.insert_text((MARGIN, y + 6), "Results", fontsize=BODY, fontname="hebo")
    page.insert_text(
        (MARGIN, y + 20), "Prevalence and concentration", fontsize=BODY, fontname="hebi"
    )
    y = _text_serif(
        page,
        MARGIN,
        y + 26,
        full,
        "Exposure was highly concentrated: one percent of observers saw most false signals, "
        "as the daily series in Fig. 1 shows for the whole period of the study.",
    )

    # Fig. 1: a vector bar chart with tick labels, a rotated axis title, and a
    # caption in the margin column beside it.
    chart = pymupdf.Rect(220, 470, PAGE_W - MARGIN, 640)
    page.draw_line(chart.bl, chart.br, color=(0, 0, 0), width=0.8)
    page.draw_line(chart.bl, chart.tl, color=(0, 0, 0), width=0.8)
    for i in range(24):
        h = 30 + (i * 37) % 120
        x = chart.x0 + 6 + i * 13
        page.draw_rect(
            pymupdf.Rect(x, chart.y1 - h, x + 9, chart.y1), color=None, fill=(0.9, 0.4, 0.1)
        )
    for i, tick in enumerate(["0%", "2%", "4%", "6%"]):
        page.insert_text((chart.x0 - 16, chart.y1 - i * 40), tick, fontsize=6)
    page.insert_text(
        (chart.x0 + 4, chart.y1 + 9), "1 8 15 22 29 5 12 19 26 August September", fontsize=6
    )
    page.insert_text((chart.x0 - 22, chart.y1 - 20), "Share of exposures", fontsize=6, rotate=90)
    _text(
        page,
        MARGIN,
        470,
        150,
        "Fig. 1. Daily share of false signals. Bars show the percentage of all exposures that "
        "came from false sources on each day of the study, summed across all observers.",
        size=8,
    )

    # --- Page 2 -----------------------------------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    page.insert_text((MARGIN, 30), "RESEARCH | RESEARCH ARTICLE", fontsize=8, fontname="hebo")
    _footer(page, 2)
    _watermark(page)
    y = _text_serif(
        page,
        MARGIN,
        60,
        full,
        "These results suggest that platforms could focus on the few sources that matter most.",
    )
    page.insert_text((MARGIN, y + 10), "REFERENCES AND NOTES", fontsize=8, fontname="hebo")
    _text(
        page,
        MARGIN,
        y + 16,
        full,
        "1. A. Author, J. Things 3, 1-5 (2001). 2. B. Writer, Proc. Stuff 12, 20-30 (2010). "
        "3. C. Person, Collected Works, Vol. 4. Big Book (Press, 2012). "
        "4. D. Last, Nature 1, 1 (2020).",
        size=8,
    )

    # --- Page 3: the publisher's cover sheet -------------------------------------
    page = doc.new_page(width=PAGE_W, height=PAGE_H)
    _footer(page, 3)
    _watermark(page)
    _text(page, MARGIN, 80, full, ARTICLE_TITLE, size=12, bold=True)
    _text(page, MARGIN, 120, full, "ARTICLE TOOLS http://journals.example.org/content/3/1", size=8)
    _text(
        page,
        MARGIN,
        160,
        full,
        "PERMISSIONS http://journals.example.org/help/reprints-and-permissions",
        size=8,
    )
    _text(page, MARGIN, 200, full, "Use of this article is subject to the Terms of Service", size=8)

    data = doc.tobytes()
    doc.close()
    return data


def _text_serif(page: pymupdf.Page, x: float, y: float, w: float, text: str) -> float:
    rect = pymupdf.Rect(x, y, x + w, y + 400)
    leftover = page.insert_textbox(rect, text, fontsize=BODY, fontname="tiro")
    return y + (400 - leftover if leftover >= 0 else 400) + BODY * 0.8


# --- Books ------------------------------------------------------------------------


def epub_book() -> bytes:
    """A minimal two-chapter EPUB 3 book, built by hand so the test shows its structure."""
    import io
    import zipfile

    chapter = """<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><head><title>{title}</title></head>
<body><h1>{title}</h1><p>{text}</p></body></html>"""
    files = {
        "META-INF/container.xml": """<?xml version="1.0"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
<rootfiles><rootfile full-path="book.opf" media-type="application/oebps-package+xml"/>
</rootfiles></container>""",
        "book.opf": """<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="id">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
<dc:identifier id="id">test-book</dc:identifier><dc:title>The Lighthouse Keeper</dc:title>
<dc:language>en</dc:language></metadata>
<manifest>
<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>
<item id="c2" href="c2.xhtml" media-type="application/xhtml+xml"/>
</manifest><spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>""",
        "c1.xhtml": chapter.format(
            title="Chapter One",
            text="The keeper climbed the stairs every evening to light the great lamp. " * 6,
        ),
        "c2.xhtml": chapter.format(
            title="Chapter Two",
            text="One night the lamp would not light, and the ships drew closer. " * 6,
        ),
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        # The mimetype entry must come first and be stored uncompressed.
        z.writestr("mimetype", "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        for name, text in files.items():
            z.writestr(name, text, compress_type=zipfile.ZIP_DEFLATED)
    return buffer.getvalue()
