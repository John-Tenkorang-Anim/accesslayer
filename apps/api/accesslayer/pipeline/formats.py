"""Accept more than PDFs: e-books and plain text become PDF pages first.

PyMuPDF opens EPUB, MOBI, FictionBook, XPS and plain text natively. We lay
reflowable formats out on standard pages and convert them to PDF, so every
later stage (layout analysis, figures, "view original") works unchanged.
The book's table of contents is carried over as PDF bookmarks.
"""

from __future__ import annotations

import contextlib

import pymupdf

from accesslayer.pipeline.errors import PermanentError

FORMATS = {
    "pdf": "PDF",
    "epub": "EPUB e-book",
    "mobi": "Kindle (MOBI) e-book",
    "fb2": "FictionBook e-book",
    "xps": "XPS document",
    "txt": "plain text",
}
ACCEPTED_EXTENSIONS = tuple(f".{ext}" for ext in FORMATS)

BOOK_PAGE = pymupdf.paper_rect("letter")
BOOK_FONT_SIZE = 11


def detect_format(filename: str, data: bytes) -> str | None:
    """Recognise a file by its content first; the name only breaks ties."""
    head = data[:4096]
    name = filename.lower()
    if head.startswith(b"%PDF-"):
        return "pdf"
    if head.startswith(b"PK"):  # a zip container
        if b"application/epub+zip" in head:
            return "epub"
        if name.endswith(".xps") or b"FixedDocumentSequence" in data[:65536]:
            return "xps"
        return None
    if data[60:68] == b"BOOKMOBI":
        return "mobi"
    if b"<FictionBook" in head:
        return "fb2"
    if name.endswith(".txt"):
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            return None
        return "txt"
    return None


def to_pdf(data: bytes, kind: str) -> bytes:
    """Return PDF bytes for any supported format (PDFs are returned unchanged)."""
    if kind == "pdf":
        return data
    try:
        source = pymupdf.open(stream=data, filetype=kind)
    except Exception as exc:
        raise PermanentError(
            f"This {FORMATS.get(kind, 'file')} could not be opened. It may be damaged or "
            "protected with DRM.",
            code="corrupt_file",
        ) from exc
    try:
        if source.needs_pass:
            raise PermanentError(
                "This file is password protected. Remove the password and upload it again.",
                code="password_protected",
            )
        if source.is_reflowable:
            source.layout(rect=BOOK_PAGE, fontsize=BOOK_FONT_SIZE)
        pdf = pymupdf.open("pdf", source.convert_to_pdf())
        toc = source.get_toc(simple=True)
        if toc:
            with contextlib.suppress(Exception):  # a bad TOC should not sink the book
                pdf.set_toc(toc)
        return pdf.tobytes(garbage=3, deflate=True)
    finally:
        source.close()
