"""Words inside figures that are pictures.

A chart exported as an image (a PNG from R or Excel) carries its title,
subtitle, legend, place names and source line as pixels: the PDF has no text
for them. Text recognition (OCR) reads them back, so the figure is not left
nameless and its words can be listed, searched and read aloud.

OCR runs on this server, never through a model, and only on figures with no
words of their own. Two engines are supported, whichever is installed:

- RapidOCR (``pip install "accesslayer[ocr]"``), good on chart lettering;
- Tesseract, through PyMuPDF, which also reads scanned pages.

Without either, the figure says its words could not be read; nothing is
guessed. Recognised text can be wrong, so it is always marked as read by OCR.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import cache
from statistics import median

import pymupdf

from accesslayer.pipeline.primitives import Rect, normalize_space

log = logging.getLogger(__name__)

MIN_SCORE = 0.75
"""Lines the engine is less sure of than this are dropped (RapidOCR scores 0-1).

Rotated axis titles come back as fragments ("Share o d e e rso") scored about 0.65.
"""
MIN_HEIGHT = 5.0
"""Points. Smaller marks are specks or clipped glyphs, not readable words."""
RENDER_DPI = 300


@dataclass
class ImageLine:
    text: str
    rect: Rect
    """In page points."""
    score: float = 1.0


@dataclass
class ImageText:
    lines: list[ImageLine]
    title: str | None = None
    """The figure's own title, printed in it (large type at the top)."""


@cache
def engine() -> str | None:
    """The OCR engine on this machine: "rapidocr", "tesseract" or None."""
    try:
        import rapidocr  # noqa: F401

        return "rapidocr"
    except ImportError:
        pass
    try:
        pymupdf.get_tessdata()
        return "tesseract"
    except Exception:
        return None


def read_image_text(page: pymupdf.Page, rect: Rect) -> ImageText | None:
    """Read the words in a region of a page, or None if no engine is installed."""
    kind = engine()
    if kind is None:
        return None
    try:
        lines = _rapidocr(page, rect) if kind == "rapidocr" else _tesseract(page, rect)
    except Exception as exc:  # a broken model file or a crash must not sink the document
        log.warning("Text recognition failed on page %s: %s", page.number + 1, exc)
        return ImageText(lines=[])
    lines = [
        ln
        for ln in lines
        if ln.score >= MIN_SCORE
        and ln.rect.height >= MIN_HEIGHT
        and re.search(r"[A-Za-z0-9]", ln.text)
    ]
    if lines and sum(_noise(ln.text) for ln in lines) >= 0.4 * len(lines):
        # Mostly noise: a photograph or a grid of samples (handwritten digits),
        # whose shapes the engine mistakes for characters. It has no words.
        return ImageText(lines=[])
    lines = [ln for ln in lines if not _garbled(ln.text)]
    lines.sort(key=lambda ln: (round(ln.rect.y0 / 4), ln.rect.x0))
    return ImageText(lines=lines, title=title_of(lines, rect))


def _garbled(text: str) -> bool:
    """'99222222335566000002', '8886b666L': shapes read as characters, not printed text.

    Judged word by word: "to 2 km" is fine, "8886b666L" is not.
    """
    return any(
        re.search(r"\d{7,}", word) or re.search(r"\d[A-Za-z]+\d|[A-Za-z]\d+[A-Za-z]{2}", word)
        for word in text.split()
    )


def _noise(text: str) -> float:
    """How much a line counts as noise: a garbled run fully, a lone character half.

    One letter is common in a diagram ("Q", "K", "V"); a page of them is a photo.
    """
    if _garbled(text):
        return 1.0
    return 0.5 if len(text.replace(" ", "")) <= 1 else 0.0


def title_of(lines: list[ImageLine], rect: Rect) -> str | None:
    """The title printed at the top of a chart: the first line, in larger type.

    A title is near the top, has words, and is set taller than the figure's
    usual text (tick labels, legend entries, place names).
    """
    worded = [ln for ln in lines if len(re.findall(r"[A-Za-z]{2,}", ln.text)) >= 2]
    if not worded or len(lines) < 2:
        return None
    usual = median(ln.rect.height for ln in lines)
    top = rect.y0 + 0.3 * rect.height
    candidates = [ln for ln in worded if ln.rect.y0 <= top and ln.rect.height >= 1.15 * usual]
    if not candidates:
        return None
    first = min(candidates, key=lambda ln: ln.rect.y0)
    # A title can wrap onto a second line of the same size.
    parts = [first]
    for ln in sorted(lines, key=lambda ln: ln.rect.y0):
        last = parts[-1]
        if ln is last or ln.rect.y0 <= last.rect.y0:
            continue
        same_size = abs(ln.rect.height - first.rect.height) <= 0.15 * first.rect.height
        # A title wraps because its line was full: what follows is no wider.
        # A wider line below is the subtitle.
        narrower = ln.rect.width <= 1.02 * last.rect.width
        if same_size and narrower and 0 <= ln.rect.y0 - last.rect.y1 < 0.6 * first.rect.height:
            parts.append(ln)
        else:
            break
    return normalize_space(" ".join(p.text for p in parts))


def _render(page: pymupdf.Page, rect: Rect) -> tuple[pymupdf.Pixmap, float]:
    zoom = RENDER_DPI / 72
    clip = pymupdf.Rect(rect.x0, rect.y0, rect.x1, rect.y1)
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), clip=clip, alpha=False)
    return pix, zoom


def _rapidocr(page: pymupdf.Page, rect: Rect) -> list[ImageLine]:
    pix, zoom = _render(page, rect)
    result = _rapid_engine()(pix.tobytes("png"))
    boxes = getattr(result, "boxes", None)
    texts = getattr(result, "txts", None)
    scores = getattr(result, "scores", None)
    if boxes is None or texts is None:
        return []
    lines = []
    for box, text, score in zip(boxes, texts, scores or [1.0] * len(texts), strict=False):
        xs = [float(p[0]) for p in box]
        ys = [float(p[1]) for p in box]
        lines.append(
            ImageLine(
                text=normalize_space(str(text)),
                rect=Rect(
                    rect.x0 + min(xs) / zoom,
                    rect.y0 + min(ys) / zoom,
                    rect.x0 + max(xs) / zoom,
                    rect.y0 + max(ys) / zoom,
                ),
                score=float(score),
            )
        )
    return lines


@cache
def _rapid_engine():
    from rapidocr import RapidOCR

    return RapidOCR()


def _tesseract(page: pymupdf.Page, rect: Rect) -> list[ImageLine]:
    pix, zoom = _render(page, rect)
    ocr = pymupdf.open("pdf", pix.pdfocr_tobytes(language="eng"))
    try:
        scanned = ocr[0]
        scale = rect.width / scanned.rect.width
        lines = []
        for block in scanned.get_text("dict").get("blocks", []):
            for line in block.get("lines", []):
                text = normalize_space(" ".join(s["text"] for s in line["spans"]))
                if not text:
                    continue
                x0, y0, x1, y1 = line["bbox"]
                lines.append(
                    ImageLine(
                        text=text,
                        rect=Rect(
                            rect.x0 + x0 * scale,
                            rect.y0 + y0 * scale,
                            rect.x0 + x1 * scale,
                            rect.y0 + y1 * scale,
                        ),
                    )
                )
        return lines
    finally:
        ocr.close()
