"""Accounts: each person sees and changes only their own documents."""

from __future__ import annotations

import pytest
from conftest import sign_in
from fastapi.testclient import TestClient
from pdf_factory import two_column_paper

from accesslayer import auth
from accesslayer.api.app import create_app
from accesslayer.config import get_settings
from accesslayer.db import AuthSession, Document, JobState, User, session_scope, utcnow
from accesslayer.jobs.worker import Worker

PASSWORD = "a long enough password"


@pytest.fixture
def app():
    return create_app()


def upload(client) -> str:
    files = {"file": ("paper.pdf", two_column_paper(), "application/pdf")}
    r = client.post("/documents", files=files)
    assert r.status_code == 202, r.text
    return r.json()["id"]


def test_sign_up_sign_out_and_sign_in_again(app):
    with TestClient(app) as c:
        assert c.get("/auth/me").status_code == 401
        account = sign_in(c, "Ada@Example.org")
        assert account["email"] == "ada@example.org"
        assert c.get("/auth/me").json()["email"] == "ada@example.org"

        cookie = c.cookies.get(auth.COOKIE)
        assert cookie
        with session_scope() as s:  # only a hash of the token is kept
            assert s.get(AuthSession, auth._token_id(cookie)) is not None
            assert s.query(User).one().password_hash.startswith("scrypt$")

        assert c.post("/auth/logout").status_code == 204
        assert c.get("/auth/me").status_code == 401
        assert c.get("/documents").status_code == 401

        r = c.post("/auth/login", json={"email": "ada@example.org", "password": PASSWORD})
        assert r.status_code == 200
        assert c.get("/documents").status_code == 200


def test_the_cookie_is_http_only_and_secure_behind_https(app):
    with TestClient(app) as c:
        r = c.post(
            "/auth/signup",
            json={"email": "a@example.org", "password": PASSWORD},
            headers={"X-Forwarded-Proto": "https"},
        )
        cookie = r.headers["set-cookie"].lower()
        assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie


def test_a_stolen_cookie_stops_working_after_sign_out(app):
    with TestClient(app) as c:
        sign_in(c)
        token = c.cookies.get(auth.COOKIE)
        c.post("/auth/logout")
    with TestClient(app, cookies={auth.COOKIE: token}) as thief:
        assert thief.get("/documents").status_code == 401


def test_an_expired_session_is_refused(app):
    with TestClient(app) as c:
        sign_in(c)
        with session_scope() as s:
            for row in s.query(AuthSession):
                row.expires_at = utcnow()
        assert c.get("/auth/me").status_code == 401


def test_nobody_else_can_list_open_or_change_my_document(app):
    with TestClient(app) as mine, TestClient(app) as theirs:
        sign_in(mine, "me@example.org")
        sign_in(theirs, "them@example.org")
        doc_id = upload(mine)
        assert Worker().run_once()

        assert [d["id"] for d in mine.get("/documents").json()] == [doc_id]
        assert theirs.get("/documents").json() == []
        for path in (
            f"/documents/{doc_id}",
            f"/documents/{doc_id}/semantic",
            f"/documents/{doc_id}/original",
            f"/documents/{doc_id}/pages/1/image",
            f"/documents/{doc_id}/annotations",
        ):
            assert theirs.get(path).status_code == 404, path
            assert mine.get(path).status_code == 200, path
        assert theirs.delete(f"/documents/{doc_id}").status_code == 404
        assert theirs.post(f"/documents/{doc_id}/retry").status_code == 404
        assert mine.get(f"/documents/{doc_id}").status_code == 200


def test_signed_out_requests_are_refused(app):
    with TestClient(app) as c:
        assert c.get("/documents").status_code == 401
        files = {"file": ("paper.pdf", two_column_paper(), "application/pdf")}
        assert c.post("/documents", files=files).status_code == 401
        assert c.post("/documents/example").status_code == 401


def test_the_first_account_keeps_documents_from_before_accounts(app):
    with session_scope() as s:
        s.add(
            Document(
                id="doc_before",
                filename="old.pdf",
                status=JobState.READY,
                sha256="0" * 64,
                size_bytes=1,
            )
        )
    with TestClient(app) as first, TestClient(app) as second:
        sign_in(first, "owner@example.org")
        sign_in(second, "guest@example.org")
        assert [d["id"] for d in first.get("/documents").json()] == ["doc_before"]
        assert second.get("/documents").json() == []


def test_one_account_per_email(app):
    with TestClient(app) as c:
        sign_in(c, "a@example.org")
        r = c.post("/auth/signup", json={"email": "A@example.org ", "password": PASSWORD})
        assert r.status_code == 409


@pytest.mark.parametrize(
    ("email", "password"),
    [("not an email", PASSWORD), ("a@example.org", "short")],
)
def test_bad_sign_up_details_are_explained(app, email, password):
    with TestClient(app) as c:
        r = c.post("/auth/signup", json={"email": email, "password": password})
        assert r.status_code == 422
        assert isinstance(r.json()["detail"], str)


def test_wrong_password_and_unknown_email_get_the_same_answer(app):
    with TestClient(app) as c:
        sign_in(c, "a@example.org")
        c.post("/auth/logout")
        wrong = c.post("/auth/login", json={"email": "a@example.org", "password": "x" * 12})
        unknown = c.post("/auth/login", json={"email": "b@example.org", "password": "x" * 12})
        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json()["detail"] == unknown.json()["detail"]


def test_repeated_wrong_passwords_are_slowed_down(app):
    with TestClient(app) as c:
        sign_in(c, "a@example.org")
        c.post("/auth/logout")
        for _ in range(auth._Throttle.LIMIT):
            r = c.post("/auth/login", json={"email": "a@example.org", "password": "wrong guess!"})
            assert r.status_code == 401
        r = c.post("/auth/login", json={"email": "a@example.org", "password": PASSWORD})
        assert r.status_code == 429


def test_sign_up_can_be_turned_off(monkeypatch):
    monkeypatch.setenv("ACCESSLAYER_ALLOW_SIGNUP", "false")
    get_settings.cache_clear()
    with TestClient(create_app()) as c:
        r = c.post("/auth/signup", json={"email": "a@example.org", "password": PASSWORD})
        assert r.status_code == 403


def test_accounts_can_be_made_on_the_command_line(monkeypatch, capsys, app):
    from accesslayer import users

    monkeypatch.setattr(users.getpass, "getpass", lambda _prompt: PASSWORD)
    assert users.main(["create", "Owner@example.org"]) == 0
    assert users.main(["create", "owner@example.org"]) == 1
    assert "already an account" in capsys.readouterr().err

    with TestClient(app) as c:
        r = c.post("/auth/login", json={"email": "owner@example.org", "password": PASSWORD})
        assert r.status_code == 200
        monkeypatch.setattr(users.getpass, "getpass", lambda _prompt: "another long password")
        assert users.main(["password", "owner@example.org"]) == 0
        assert c.get("/auth/me").status_code == 401  # signed out everywhere

    assert users.main(["list"]) == 0
    assert "owner@example.org\t0 documents" in capsys.readouterr().out


def test_changes_are_saved_before_the_response_is_sent():
    """A browser that acts on a response at once must find the change saved."""
    from typing import get_args

    from accesslayer.api.routes import SessionDep

    assert get_args(SessionDep)[1].scope == "function"
