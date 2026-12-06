"""API + job queue integration: upload -> queue -> worker -> IR -> API."""

from datetime import timedelta

import pytest
from conftest import sign_in
from fastapi.testclient import TestClient
from pdf_factory import two_column_paper

from accesslayer.api.app import create_app
from accesslayer.db import Document, Job, session_scope, utcnow
from accesslayer.jobs import queue
from accesslayer.jobs.worker import Worker


@pytest.fixture
def client():
    with TestClient(create_app()) as c:
        sign_in(c)
        yield c


def upload(client, data=None, name="paper.pdf"):
    return client.post(
        "/documents",
        files={"file": (name, data if data is not None else two_column_paper(), "application/pdf")},
    )


def test_full_flow_upload_process_read_feedback_delete(client):
    response = upload(client)
    assert response.status_code == 202
    doc_id = response.json()["id"]
    assert response.json()["status"] == "QUEUED"

    # The request returned before processing; the IR is not available yet.
    assert client.get(f"/documents/{doc_id}/semantic").status_code == 409

    assert Worker().run_once() is True
    detail = client.get(f"/documents/{doc_id}").json()
    assert detail["status"] == "READY"
    assert detail["title"] == "Accessible Reading of Scientific Papers"
    assert {s["state"] for s in detail["stages"]} <= {"done", "skipped"}
    assert next(s for s in detail["stages"] if s["key"] == "OCR")["state"] == "skipped"
    assert set(detail["timings_ms"]) >= {"PARSING", "LAYOUT", "VALIDATING"}

    ir = client.get(f"/documents/{doc_id}/semantic").json()
    assert ir["schema_version"] == "0.1" and ir["nodes"]

    table = next(n for n in ir["nodes"] if n["type"] == "table")
    bbox = table["source"][0]["bbox"]
    image = client.get(f"/documents/{doc_id}/pages/1/image", params=bbox)
    assert image.status_code == 200 and image.content.startswith(b"\x89PNG")

    fb = client.post(
        f"/documents/{doc_id}/feedback",
        json={"node_id": table["id"], "rating": "partially", "problems": ["incorrect"]},
    )
    assert fb.status_code == 201

    assert client.delete(f"/documents/{doc_id}").status_code == 204
    assert client.get(f"/documents/{doc_id}").status_code == 404
    with session_scope() as session:
        assert session.query(Job).filter_by(document_id=doc_id).count() == 0


def test_rejects_non_pdf_and_empty_files(client):
    assert upload(client, b"PK\x03\x04 not a book", "report.docx").status_code == 415
    assert upload(client, b"\xff\xfe\x00binary", "notes.txt").status_code == 415
    assert upload(client, b"just text", "fake.pdf").status_code == 415
    assert upload(client, b"", "empty.pdf").status_code == 422


def test_rejects_files_over_the_size_limit(client, monkeypatch):
    from accesslayer.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    response = upload(client)
    assert response.status_code == 413 and "limit" in response.json()["detail"]


def test_corrupt_pdf_fails_with_a_readable_message_and_no_retry(client):
    doc_id = upload(client, b"%PDF-1.4 garbage").json()["id"]
    Worker().run_once()
    detail = client.get(f"/documents/{doc_id}").json()
    assert detail["status"] == "FAILED"
    assert detail["error"]["code"] == "corrupt_pdf"
    assert detail["error"]["retryable"] is False
    assert "damaged" in detail["error"]["message"]
    assert any(s["state"] == "stopped" for s in detail["stages"])


def test_transient_failure_is_retried_with_backoff(client, monkeypatch):
    import accesslayer.jobs.worker as worker_module

    calls = {"n": 0}
    real = worker_module.run_pipeline

    def flaky(**kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("simulated worker crash")
        return real(**kwargs)

    monkeypatch.setattr(worker_module, "run_pipeline", flaky)
    doc_id = upload(client).json()["id"]

    worker = Worker()
    worker.run_once()
    detail = client.get(f"/documents/{doc_id}").json()
    assert detail["status"] == "QUEUED" and detail["error"]["will_retry"] is True

    worker.run_once()
    assert client.get(f"/documents/{doc_id}").json()["status"] == "READY"
    assert calls["n"] == 2


def test_manual_retry_after_failure_and_conflict_while_running(client):
    doc_id = upload(client, b"%PDF-1.4 garbage").json()["id"]
    # Still queued: a retry would duplicate work.
    assert client.post(f"/documents/{doc_id}/retry").status_code == 409
    Worker().run_once()
    assert client.post(f"/documents/{doc_id}/retry").status_code == 202
    assert client.get(f"/documents/{doc_id}").json()["status"] == "QUEUED"


def test_expired_lease_lets_another_worker_reclaim_the_job(client):
    upload(client)
    with session_scope() as session:
        job = queue.claim_next(session, "worker-a")  # worker A claims, then "crashes"
        job.lease_expires_at = utcnow() - timedelta(seconds=1)

    with session_scope() as session:
        reclaimed = queue.claim_next(session, "worker-b")
        assert reclaimed is not None and reclaimed.locked_by == "worker-b"
        assert reclaimed.attempts == 2


def test_only_one_worker_can_claim_a_job(client):
    upload(client)
    with session_scope() as session:
        assert queue.claim_next(session, "worker-a") is not None
    with session_scope() as session:
        assert queue.claim_next(session, "worker-b") is None


def test_ai_flag_is_ignored_when_server_has_no_ai(client):
    response = client.post(
        "/documents",
        files={"file": ("p.pdf", two_column_paper(), "application/pdf")},
        data={"use_ai": "true"},
    )
    assert response.json()["ai_enabled"] is False
    assert client.get("/config").json()["ai_available"] is False


def test_unknown_document_ids(client):
    assert client.get("/documents/doc_00000000000000000000").status_code == 404
    assert client.get("/documents/../../etc").status_code == 404
    with session_scope() as session:
        assert session.query(Document).count() == 0


def test_api_front_page_points_to_the_web_app(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Open AccessLayer" in response.text and "http://localhost:3000" in response.text


def test_books_and_plain_text_are_read_too(client):
    from pdf_factory import epub_book

    response = upload(client, epub_book(), "lighthouse.epub")
    assert response.status_code == 202, response.text
    doc_id = response.json()["id"]
    assert Worker().run_once()
    ir = client.get(f"/documents/{doc_id}/semantic").json()
    headings = [n["text"] for n in ir["nodes"] if n["type"] == "heading"]
    assert "Chapter Two" in headings
    text = " ".join(n.get("text", "") for n in ir["nodes"] if n["type"] == "paragraph")
    assert "The keeper climbed the stairs" in text

    story = "A short story\n\nIt was a quiet morning when the letter arrived.\n" * 3
    response = upload(client, story.encode(), "story.txt")
    assert response.status_code == 202
    assert Worker().run_once()
    doc_id = response.json()["id"]
    assert client.get(f"/documents/{doc_id}").json()["status"] == "READY"


def test_example_document_is_labeled_and_opened_once(client):
    first = client.post("/documents/example")
    assert first.status_code == 202
    assert "example" in first.json()["filename"].lower()
    again = client.post("/documents/example")
    assert again.json()["id"] == first.json()["id"]
    assert Worker().run_once() is True
    detail = client.get(f"/documents/{first.json()['id']}").json()
    assert detail["status"] == "READY"
    client.delete(f"/documents/{first.json()['id']}")
