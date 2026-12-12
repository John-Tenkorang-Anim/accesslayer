"""Study tools: annotations, explain, ask, and native figure export."""

import pytest
from conftest import sign_in
from fastapi.testclient import TestClient
from pdf_factory import journal_article, two_column_paper

from accesslayer.ai.gateway import ModelGateway
from accesslayer.ai.types import (
    Answer,
    Explanation,
    FigureMatch,
    FigureMatches,
    ModelCall,
    ModelUnavailable,
    Source,
    Term,
)
from accesslayer.api.app import create_app
from accesslayer.api.study import get_gateway
from accesslayer.db import Annotation, Prediction, session_scope
from accesslayer.jobs.worker import Worker


class StudyProvider:
    name = "fake"
    model = "fake-model-1"

    def __init__(self):
        self.explain_requests = []
        self.ask_requests = []
        self.find_requests = []

    def explain(self, req):
        self.explain_requests.append(req)
        return ModelCall(
            output=Explanation(
                explanation=f"Simple version for {req.level}.",
                key_terms=[Term(term="exposure", meaning="seeing something")],
            ),
            model=self.model,
            latency_ms=5.0,
        )

    def find_figures(self, req):
        self.find_requests.append(req)
        first = req.figures[0][0]
        return ModelCall(
            output=FigureMatches(
                matches=[
                    FigureMatch(key=first, why="Its caption matches."),
                    FigureMatch(key="doc_made_up/n1", why="Not a real figure."),
                ]
            ),
            model=self.model,
            latency_ms=5.0,
        )

    def ask(self, req):
        self.ask_requests.append(req)
        return ModelCall(
            output=Answer(
                text="The paper says most exposure came from a few sources.",
                sources=[Source(title="Background", url="https://example.org/a")]
                if req.web_search
                else [],
            ),
            model=self.model,
            latency_ms=5.0,
        )


@pytest.fixture
def provider():
    return StudyProvider()


@pytest.fixture
def client(provider):
    app = create_app()
    app.dependency_overrides[get_gateway] = lambda: ModelGateway(provider)
    with TestClient(app) as c:
        sign_in(c)
        yield c


def ready_document(client, data=None):
    files = {"file": ("paper.pdf", data or two_column_paper(), "application/pdf")}
    doc_id = client.post("/documents", files=files).json()["id"]
    assert Worker().run_once()
    ir = client.get(f"/documents/{doc_id}/semantic").json()
    return doc_id, ir


def first_paragraph(ir):
    return next(n for n in ir["nodes"] if n["type"] == "paragraph" and len(n["text"]) > 40)


def test_annotation_lifecycle_and_delete_with_document(client):
    doc_id, ir = ready_document(client)
    para = first_paragraph(ir)
    word = para["text"].split()[1]
    start = para["text"].index(word)

    created = client.post(
        f"/documents/{doc_id}/annotations",
        json={"node_id": para["id"], "start": start, "end": start + len(word), "quote": "x"},
    )
    assert created.status_code == 201
    ann = created.json()
    assert ann["quote"] == word  # taken from the document, not from the client
    assert ann["color"] == "yellow" and ann["note"] is None

    patched = client.patch(
        f"/documents/{doc_id}/annotations/{ann['id']}", json={"note": "  Look this up  "}
    ).json()
    assert patched["note"] == "Look this up"
    listed = client.get(f"/documents/{doc_id}/annotations").json()
    assert [a["id"] for a in listed] == [ann["id"]]

    bad = client.post(
        f"/documents/{doc_id}/annotations",
        json={"node_id": para["id"], "start": 0, "end": 10_000, "quote": ""},
    )
    assert bad.status_code == 422

    assert client.delete(f"/documents/{doc_id}").status_code == 204
    with session_scope() as session:
        assert session.query(Annotation).count() == 0


def test_explain_passage_selection_and_summary(client, provider):
    doc_id, ir = ready_document(client)
    para = first_paragraph(ir)

    r = client.post(f"/documents/{doc_id}/explain", json={"node_id": para["id"], "level": "grade1"})
    assert r.status_code == 200
    body = r.json()
    assert body["output"]["explanation"] == "Simple version for grade1."
    assert body["model"] == "fake-model-1" and body["prompt_version"] == "explain-v1"
    assert provider.explain_requests[-1].passage == para["text"]
    assert provider.explain_requests[-1].context  # section around the passage

    # The same request again is served from the cache.
    client.post(f"/documents/{doc_id}/explain", json={"node_id": para["id"], "level": "grade1"})
    assert len(provider.explain_requests) == 1

    quote = para["text"][:30]
    client.post(f"/documents/{doc_id}/explain", json={"node_id": para["id"], "quote": quote})
    assert provider.explain_requests[-1].passage == quote.strip()
    wrong = client.post(
        f"/documents/{doc_id}/explain", json={"node_id": para["id"], "quote": "not in it"}
    )
    assert wrong.status_code == 422

    summary = client.post(f"/documents/{doc_id}/explain", json={"level": "grade5"})
    assert summary.status_code == 200
    assert provider.explain_requests[-1].kind == "summary"
    assert ir["title"] in provider.explain_requests[-1].passage


def test_ask_with_history_focus_and_web_search(client, provider):
    doc_id, ir = ready_document(client)
    para = first_paragraph(ir)
    r = client.post(
        f"/documents/{doc_id}/ask",
        json={
            "question": "What does this mean?",
            "node_id": para["id"],
            "web_search": True,
            "history": [
                {"role": "user", "text": "Hi"},
                {"role": "assistant", "text": "Hello"},
            ],
        },
    )
    assert r.status_code == 200
    assert r.json()["output"]["sources"][0]["url"] == "https://example.org/a"
    req = provider.ask_requests[-1]
    assert req.focus == para["text"] and req.web_search and len(req.history) == 2
    assert ir["title"] in req.document_text

    # Asking is never cached: the same question asks the model again.
    client.post(f"/documents/{doc_id}/ask", json={"question": "What does this mean?"})
    assert len(provider.ask_requests) == 2
    with session_scope() as session:
        assert session.query(Prediction).filter_by(task="ask").count() == 2


def test_ai_off_gives_a_clear_message():
    app = create_app()
    app.dependency_overrides[get_gateway] = lambda: None
    with TestClient(app) as client:
        sign_in(client)
        doc_id, _ = ready_document(client)
        r = client.post(f"/documents/{doc_id}/explain", json={})
        assert r.status_code == 503
        assert "Settings page" in r.json()["detail"]


def test_an_unusable_key_says_why_instead_of_try_again(client, provider):
    doc_id, _ = ready_document(client)
    reason = "The Anthropic account for the saved key has run out of credit."

    def out_of_credit(req):
        raise ModelUnavailable(reason)

    provider.explain = provider.ask = out_of_credit
    for path, body in (("explain", {}), ("ask", {"question": "What is this about?"})):
        r = client.post(f"/documents/{doc_id}/{path}", json=body)
        assert r.status_code == 503
        assert r.json()["detail"] == reason


def test_figure_is_served_as_svg_not_a_screenshot(client):
    doc_id, ir = ready_document(client, journal_article())
    fig = next(n for n in ir["nodes"] if n["type"] == "figure")
    r = client.get(f"/documents/{doc_id}/figures/{fig['id']}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("image/svg+xml")
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert b"<text" in r.content
    # Second request comes from the stored export.
    assert client.get(f"/documents/{doc_id}/figures/{fig['id']}").content == r.content
    assert client.get(f"/documents/{doc_id}/figures/../x").status_code == 404
    # The web app asks for the type alone.
    head = client.head(f"/documents/{doc_id}/figures/{fig['id']}")
    assert head.status_code == 200 and head.content == b""
    assert head.headers["content-type"].startswith("image/svg+xml")


def test_practice_questions_point_at_real_passages(client, provider):
    from accesslayer.ai.types import PracticeQuestion, PracticeSet

    def practice(req):
        provider.practice_requests = [*getattr(provider, "practice_requests", []), req]
        first = req.passages[0][0]
        return ModelCall(
            output=PracticeSet(
                questions=[
                    PracticeQuestion(
                        question="What is measured?", answer="Exposure.", passage_id=first
                    ),
                    PracticeQuestion(question="Made up?", answer="No.", passage_id="n_missing"),
                ]
            ),
            model=provider.model,
            latency_ms=5.0,
        )

    provider.practice = practice
    doc_id, ir = ready_document(client)
    heading = next(n for n in ir["nodes"] if n["type"] == "heading")
    r = client.post(
        f"/documents/{doc_id}/practice",
        json={"node_id": heading["id"], "avoid": ["Old question?"]},
    )
    assert r.status_code == 200, r.text
    questions = r.json()["output"]["questions"]
    assert [q["question"] for q in questions] == ["What is measured?"]
    req = provider.practice_requests[0]
    assert req.avoid == ("Old question?",)
    ids = {n["id"] for n in ir["nodes"]}
    assert all(pid in ids for pid, _ in req.passages)
    assert not any(pid == heading["id"] for pid, _ in req.passages)


def test_a_note_can_be_pinned_to_a_section_without_highlighting(client):
    doc_id, ir = ready_document(client)
    heading = next(n for n in ir["nodes"] if n["type"] == "heading")
    url = f"/documents/{doc_id}/annotations"
    empty = client.post(url, json={"node_id": heading["id"], "start": 0, "end": 0, "quote": ""})
    assert empty.status_code == 422
    r = client.post(
        url,
        json={"node_id": heading["id"], "start": 0, "end": 0, "quote": "", "note": "Reread this."},
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["note"] == "Reread this." and body["start"] == body["end"] == 0
    assert body["quote"] == heading["text"][:200]


def test_find_a_figure_from_a_description(client, provider):
    doc_id, ir = ready_document(client, journal_article())
    fig = next(n for n in ir["nodes"] if n["type"] == "figure")

    r = client.post("/figures/find", json={"query": "the chart with two lines"})

    assert r.status_code == 200
    # Only figures that exist are returned; a key the model made up is dropped.
    assert r.json()["matches"] == [
        {"document_id": doc_id, "figure_id": fig["id"], "why": "Its caption matches."}
    ]
    req = provider.find_requests[0]
    assert req.query == "the chart with two lines"
    assert all(key.startswith(f"{doc_id}/") for key, _ in req.figures)
