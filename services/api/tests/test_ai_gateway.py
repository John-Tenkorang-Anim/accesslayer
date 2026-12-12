"""Model gateway: caching, registry, failure isolation, and enrichment (with a fake model)."""

import pymupdf
from pdf_factory import two_column_paper

from accesslayer.ai.enrich import AIEnricher
from accesslayer.ai.gateway import ModelGateway
from accesslayer.ai.types import (
    EquationExplanation,
    FigureDescription,
    FigureRequest,
    ModelCall,
    ModelRefusal,
    ModelUnavailable,
    Symbol,
)
from accesslayer.db import Document, JobState, Prediction, session_scope
from accesslayer.pipeline import run_pipeline


class FakeProvider:
    name = "fake"
    model = "fake-model-1"

    def __init__(self, fail_with: Exception | None = None):
        self.calls = 0
        self.fail_with = fail_with

    def describe_figure(self, req):
        self.calls += 1
        if self.fail_with:
            raise self.fail_with
        return ModelCall(
            output=FigureDescription(
                figure_type="line chart",
                concise="Loss falls steadily as epochs increase.",
                detailed="A single line descends from upper left to lower right.",
                uncertain=["exact axis values are not printed"],
            ),
            model=self.model,
            latency_ms=12.0,
            input_tokens=100,
            output_tokens=40,
        )

    def explain_equation(self, req):
        self.calls += 1
        return ModelCall(
            output=EquationExplanation(
                latex=r"T = C + \alpha N + \beta M",
                explanation="Total time is compute time plus two communication terms.",
                symbols=[Symbol(symbol="T", meaning="total time")],
                uncertain=[],
            ),
            model=self.model,
            latency_ms=10.0,
        )


def make_document(doc_id="doc_aaaaaaaaaaaaaaaaaaaa"):
    with session_scope() as session:
        session.add(
            Document(
                id=doc_id,
                filename="p.pdf",
                size_bytes=1,
                sha256="x",
                ai_enabled=True,
                status=JobState.QUEUED,
            )
        )
    return doc_id


REQUEST = FigureRequest(
    image_png=b"png-bytes",
    caption="Figure 1: Loss",
    labels=["Epochs"],
    mentions=[],
    document_title="Paper",
)


def test_successful_call_is_recorded_and_traceable():
    doc_id = make_document()
    gateway = ModelGateway(FakeProvider())
    result = gateway.describe_figure(document_id=doc_id, node_id="n1", req=REQUEST)

    assert result.text == "Loss falls steadily as epochs increase."
    assert result.model == "fake-model-1" and result.prompt_version == "figure-v1"
    with session_scope() as session:
        row = session.get(Prediction, result.prediction_id)
        assert row.status == "ok" and row.input_tokens == 100 and row.latency_ms == 12.0


def test_identical_input_is_served_from_cache():
    doc_id = make_document()
    provider = FakeProvider()
    gateway = ModelGateway(provider)
    first = gateway.describe_figure(document_id=doc_id, node_id="n1", req=REQUEST)
    second = gateway.describe_figure(document_id=doc_id, node_id="n1", req=REQUEST)

    assert provider.calls == 1
    assert second.text == first.text and second.prediction_id != first.prediction_id
    with session_scope() as session:
        assert session.get(Prediction, second.prediction_id).status == "cache_hit"


def test_refusals_and_errors_return_none_and_are_recorded():
    doc_id = make_document()
    cases = (
        (ModelRefusal("policy"), "refused"),
        (TimeoutError("slow"), "error"),
        (ModelUnavailable("no credit"), "error"),
    )
    for exc, status in cases:
        gateway = ModelGateway(FakeProvider(fail_with=exc))
        assert gateway.describe_figure(document_id=doc_id, node_id="n1", req=REQUEST) is None
        with session_scope() as session:
            assert session.query(Prediction).filter_by(status=status).count() >= 1


def test_enricher_adds_descriptions_without_touching_exact_content():
    doc_id = make_document()
    pdf_bytes = two_column_paper()
    enricher = AIEnricher(
        ModelGateway(FakeProvider()), max_figures=10, max_equations=10, concurrency=2
    )
    doc = run_pipeline(
        document_id=doc_id, pdf_bytes=pdf_bytes, filename="p.pdf", max_pages=10, enricher=enricher
    )

    figure = next(n for n in doc.nodes if n.type == "figure")
    assert figure.description.text == "Loss falls steadily as epochs increase."
    assert figure.caption.startswith("Figure 1:")  # caption untouched

    eq = next(n for n in doc.nodes if n.type == "equation")
    assert eq.text == "T = C + a N + b M"  # exact text untouched
    assert eq.latex.text == r"T = C + \alpha N + \beta M"
    assert eq.symbols[0].symbol == "T"

    pdf = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    assert pdf.page_count == doc.page_count
