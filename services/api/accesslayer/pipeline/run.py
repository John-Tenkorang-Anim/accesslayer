"""The pipeline entry point: PDF bytes in, validated Semantic IR out.

    PARSING              open the PDF, check it, extract text with positions
    OCR                  recognize text on scanned pages (skipped when not needed)
    LAYOUT               remove headers/footers, find tables and figures
    SEMANTIC_PROCESSING  classify blocks, reading order, build the IR, AI enrichment
    VALIDATING           integrity checks and accessibility findings

The pipeline knows nothing about the database or HTTP. It reports progress
through the small ``Progress`` interface and receives optional AI enrichment
through ``Enricher``, so it can run in a worker, a test, or a benchmark script
unchanged.
"""

from __future__ import annotations

import logging
import re
from pathlib import PurePath
from typing import Protocol

import pymupdf

from accesslayer.db import JobState
from accesslayer.ir.schema import Issue, SemanticDocument
from accesslayer.ir.validate import validate
from accesslayer.pipeline.artifacts import (
    merge_drop_caps,
    remove_cover_sheets,
    remove_line_numbers,
    remove_page_furniture,
)
from accesslayer.pipeline.build import PageLayout, build_document
from accesslayer.pipeline.classify import body_font_name, body_font_size
from accesslayer.pipeline.code import find_code, finish_code
from accesslayer.pipeline.display_math import FontNames, find_display_math
from accesslayer.pipeline.extract import extract_page, open_pdf, page_needs_ocr, try_ocr_textpage
from accesslayer.pipeline.figure_text import read_image_text
from accesslayer.pipeline.figures import FigureRegion, detect_figures
from accesslayer.pipeline.primitives import PageContent
from accesslayer.pipeline.tables import detect_tables

log = logging.getLogger(__name__)

PIPELINE_VERSION = "0.4.0"


class Progress(Protocol):
    def enter(self, state: JobState) -> None: ...
    def skip(self, state: JobState) -> None: ...


class NullProgress:
    def enter(self, state: JobState) -> None:
        pass

    def skip(self, state: JobState) -> None:
        pass


class Enricher(Protocol):
    """Adds AI-generated content (figure descriptions, ...) to a built document."""

    def enrich(self, document: SemanticDocument, pdf: pymupdf.Document) -> SemanticDocument: ...


def run_pipeline(
    *,
    document_id: str,
    pdf_bytes: bytes,
    filename: str,
    max_pages: int,
    progress: Progress | None = None,
    enricher: Enricher | None = None,
) -> SemanticDocument:
    progress = progress or NullProgress()
    issues: list[Issue] = []

    # --- PARSING ---------------------------------------------------------------
    progress.enter(JobState.PARSING)
    pdf = open_pdf(pdf_bytes, max_pages=max_pages)
    try:
        needs_ocr = [page_needs_ocr(page) for page in pdf]
        pages: list[PageContent] = [
            extract_page(page)
            if not scanned
            else PageContent(number=page.number + 1, width=page.rect.width, height=page.rect.height)
            for page, scanned in zip(pdf, needs_ocr, strict=True)
        ]

        # --- OCR -------------------------------------------------------------------
        scanned_numbers = [i for i, flag in enumerate(needs_ocr) if flag]
        if scanned_numbers:
            progress.enter(JobState.OCR)
            _ocr_pages(pdf, pages, scanned_numbers, issues)
        else:
            progress.skip(JobState.OCR)

        # --- LAYOUT ----------------------------------------------------------------
        progress.enter(JobState.LAYOUT)
        removed = remove_page_furniture(pages)
        if removed:
            issues.append(
                Issue(
                    code="furniture_removed",
                    severity="info",
                    message=f"Removed {removed} repeated page headers, footers and page numbers "
                    "so they do not interrupt reading.",
                )
            )
        numbered = remove_line_numbers(pages)
        if numbered:
            issues.append(
                Issue(
                    code="line_numbers_removed",
                    severity="info",
                    message=f"Removed {numbered} manuscript line numbers from the margins.",
                )
            )
        covers = remove_cover_sheets(pages)
        if covers:
            issues.append(
                Issue(
                    code="cover_sheet_removed",
                    severity="info",
                    message=f"Page(s) {_page_list(covers)} are a publisher's download page "
                    "(links and terms of use), so they were left out of the reading view.",
                )
            )
        body_size = body_font_size(pages)
        body_font = body_font_name(pages)
        merge_drop_caps(pages, body_size)
        unread = 0
        layouts = []
        font_names = FontNames()
        for page, content in zip(pdf, pages, strict=True):
            code = find_code(page, content) if not content.needs_ocr else []
            code_rects = [c.rect for c in code]
            tables = detect_tables(page) if not content.ocr_unavailable else []
            # A printed data frame is aligned like a table, but it is output: code wins.
            tables = [
                t for t in tables if not any(t.rect.overlap_ratio(r) > 0.5 for r in code_rects)
            ]
            claimed = [t.rect for t in tables] + code_rects
            equations = []
            if not content.needs_ocr:
                equations = find_display_math(
                    page,
                    content,
                    body_font=body_font,
                    body_size=body_size,
                    exclude=claimed + content.image_rects + _chart_areas(content),
                    names=font_names,
                )
            figures = detect_figures(
                content, exclude=claimed + [e.rect for e in equations], body_size=body_size
            )
            unread += _read_pictures(page, content, figures)
            layouts.append(
                PageLayout(
                    content=content, tables=tables, figures=figures, equations=equations, code=code
                )
            )

        finish_code([region for layout in layouts for region in layout.code])
        if unread:
            issues.append(
                Issue(
                    code="figure_text_not_read",
                    severity="info",
                    message=f"{unread} figure(s) are pictures. Any words drawn into them "
                    "(a title, a legend, place names) are not listed, because text "
                    "recognition is not installed on this server.",
                )
            )

        # --- SEMANTIC_PROCESSING ------------------------------------------------------
        progress.enter(JobState.SEMANTIC_PROCESSING)
        document = build_document(
            document_id=document_id,
            layouts=layouts,
            fallback_title=_fallback_title(pdf, filename),
            source_kind=_source_kind(needs_ocr),
            pipeline_version=PIPELINE_VERSION,
            issues=issues,
        )
        if enricher is not None:
            document = enricher.enrich(document, pdf)

        # --- VALIDATING --------------------------------------------------------------
        progress.enter(JobState.VALIDATING)
        return validate(document)
    finally:
        pdf.close()


def _ocr_pages(
    pdf: pymupdf.Document, pages: list[PageContent], indexes: list[int], issues: list[Issue]
) -> None:
    recognized: list[int] = []
    for index in indexes:
        page = pdf[index]
        textpage = try_ocr_textpage(page)
        if textpage is None:
            pages[index].needs_ocr = True
            pages[index].ocr_unavailable = True
            continue
        content = extract_page(page, textpage=textpage, origin="ocr")
        content.needs_ocr = True
        pages[index] = content
        recognized.append(index + 1)

    if recognized:
        issues.append(
            Issue(
                code="ocr_used",
                severity="info",
                message=f"Text on page(s) {_page_list(recognized)} was recognized from images "
                "(OCR) and may contain recognition errors.",
            )
        )


def _read_pictures(page: pymupdf.Page, content: PageContent, figures: list[FigureRegion]) -> int:
    """Read the words drawn into figures that are pictures; count those left unread.

    Only a figure that is mostly one embedded image and has almost no text of
    its own is read: a vector chart's words are already real text.
    """
    unread = 0
    for figure in figures:
        if len(figure.labels) >= 2:
            continue
        pictured = sum(figure.rect.intersection_area(r) for r in content.image_rects)
        if pictured < 0.6 * figure.rect.area:
            continue
        found = read_image_text(page, figure.rect)
        if found is None:
            figure.labels_from = "not_read"
            unread += 1
            continue
        if found.lines:
            figure.labels = [line.text for line in found.lines]
            figure.labels_from = "ocr"
            figure.title = found.title
    return unread


def _chart_areas(content: PageContent) -> list:
    """Large drawing clusters (charts): their labels are not display math."""
    return [r for r in content.drawing_rects if r.width > 60 and r.height > 40]


def _source_kind(needs_ocr: list[bool]) -> str:
    if not any(needs_ocr):
        return "native"
    return "scanned" if all(needs_ocr) else "mixed"


def _fallback_title(pdf: pymupdf.Document, filename: str) -> str:
    """Title from PDF metadata when it looks real, otherwise from the file name."""
    meta_title = (pdf.metadata or {}).get("title", "") or ""
    junk = re.compile(r"(^untitled|microsoft word|\.docx?$|\.pdf$|^\s*$)", re.I)
    if len(meta_title) > 3 and not junk.search(meta_title):
        return meta_title.strip()
    stem = PurePath(filename).stem
    return re.sub(r"[_-]+", " ", stem).strip() or "Untitled document"


def _page_list(numbers: list[int]) -> str:
    return ", ".join(str(n) for n in numbers)
