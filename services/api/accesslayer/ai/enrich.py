"""AI enrichment stage: figure descriptions and equation explanations.

Runs after the deterministic IR is built, and only when the uploader opted in.
Exact content is never modified: descriptions and explanations are added in
their own ``GeneratedText`` fields next to it.
"""

from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor

import pymupdf

from accesslayer.ai.gateway import ModelGateway
from accesslayer.ai.types import EquationRequest, FigureRequest
from accesslayer.ir.schema import Equation, Figure, Issue, Paragraph, SemanticDocument

log = logging.getLogger(__name__)

FIGURE_DPI = 150
EQUATION_DPI = 220
MAX_MENTIONS = 3
CONTEXT_CHARS = 800


class AIEnricher:
    def __init__(
        self, gateway: ModelGateway, *, max_figures: int, max_equations: int, concurrency: int
    ) -> None:
        self.gateway = gateway
        self.max_figures = max_figures
        self.max_equations = max_equations
        self.concurrency = concurrency

    def enrich(self, document: SemanticDocument, pdf: pymupdf.Document) -> SemanticDocument:
        figures = [
            n for n in document.nodes if isinstance(n, Figure) and n.source and n.region_detected
        ]
        equations = [n for n in document.nodes if isinstance(n, Equation) and n.source]
        skipped = max(0, len(figures) - self.max_figures) + max(
            0, len(equations) - self.max_equations
        )
        figures, equations = figures[: self.max_figures], equations[: self.max_equations]

        # Render crops up front: PyMuPDF documents are not thread-safe.
        figure_jobs = [
            (
                fig,
                FigureRequest(
                    image_png=_crop(pdf, fig, FIGURE_DPI),
                    caption=fig.caption,
                    labels=fig.labels,
                    mentions=_mentions(document, fig),
                    document_title=document.title,
                ),
            )
            for fig in figures
        ]
        equation_jobs = [
            (
                eq,
                EquationRequest(
                    image_png=_crop(pdf, eq, EQUATION_DPI),
                    text=eq.text,
                    number=eq.number,
                    context=_preceding_text(document, eq),
                ),
            )
            for eq in equations
        ]

        doc_id = document.document_id
        with ThreadPoolExecutor(max_workers=self.concurrency) as pool:
            fig_results = list(
                pool.map(
                    lambda job: self.gateway.describe_figure(
                        document_id=doc_id, node_id=job[0].id, req=job[1]
                    ),
                    figure_jobs,
                )
            )
            eq_results = list(
                pool.map(
                    lambda job: self.gateway.explain_equation(
                        document_id=doc_id, node_id=job[0].id, req=job[1]
                    ),
                    equation_jobs,
                )
            )

        for (fig, _), description in zip(figure_jobs, fig_results, strict=True):
            fig.description = description
        for (eq, _), result in zip(equation_jobs, eq_results, strict=True):
            if result is not None:
                eq.latex, eq.explanation, eq.symbols = (
                    result.latex,
                    result.explanation,
                    result.symbols,
                )

        failed = fig_results.count(None) + eq_results.count(None)
        issues = list(document.issues)
        if failed:
            issues.append(
                Issue(
                    code="ai_partial",
                    severity="info",
                    message=f"AI descriptions could not be produced for {failed} element(s). "
                    "Their captions and original images are still available.",
                )
            )
        if skipped:
            issues.append(
                Issue(
                    code="ai_limit",
                    severity="info",
                    message=f"{skipped} figure(s) or equation(s) were not described because the "
                    "document is over this server's per-document limit.",
                )
            )
        return document.model_copy(update={"issues": issues})


def _crop(pdf: pymupdf.Document, node: Figure | Equation, dpi: int) -> bytes:
    ref = node.source[0]
    page = pdf[ref.page - 1]
    b = ref.bbox
    clip = pymupdf.Rect(b.x0 - 4, b.y0 - 4, b.x1 + 4, b.y1 + 4) & page.rect
    return page.get_pixmap(clip=clip, dpi=dpi).tobytes("png")


def _mentions(document: SemanticDocument, figure: Figure) -> list[str]:
    """Sentences that refer to this figure by number ("Figure 3", "Fig. 3")."""
    if not figure.number:
        return []
    pattern = re.compile(rf"\b(fig(ure)?\.?)\s*{re.escape(figure.number)}\b", re.I)
    found: list[str] = []
    for node in document.nodes:
        if isinstance(node, Paragraph):
            for sentence in re.split(r"(?<=[.!?])\s+", node.text):
                if pattern.search(sentence):
                    found.append(sentence)
                    if len(found) >= MAX_MENTIONS:
                        return found
    return found


def _preceding_text(document: SemanticDocument, node: Equation) -> str:
    index = next(i for i, n in enumerate(document.nodes) if n.id == node.id)
    for prev in reversed(document.nodes[:index]):
        if isinstance(prev, Paragraph):
            return prev.text[-CONTEXT_CHARS:]
    return ""
