"""Connecting a model from the app: checked, saved privately, never echoed."""

from __future__ import annotations

import os
import stat

import pytest
from fastapi.testclient import TestClient

from accesslayer.ai import connection
from accesslayer.ai.gateway import shared_gateway
from accesslayer.api import ai_settings
from accesslayer.api.app import create_app
from accesslayer.config import get_settings

KEY = "sk-ant-test-0123456789abcdefWXYZ"


@pytest.fixture
def client(monkeypatch):
    # TestClient's address is "testclient", so use an admin token here.
    monkeypatch.setenv("ACCESSLAYER_ADMIN_TOKEN", "letmein")
    get_settings.cache_clear()
    checked: list[tuple[str, str]] = []

    def fake_check(api_key: str, model: str) -> str | None:
        checked.append((api_key, model))
        return None if api_key == KEY else "Anthropic did not accept this key."

    monkeypatch.setattr(ai_settings, "check_key", fake_check)
    with TestClient(create_app(), headers={"X-AccessLayer-Admin": "letmein"}) as c:
        c.checked = checked
        yield c


def test_nothing_is_connected_at_first(client):
    body = client.get("/settings/ai").json()
    assert body["connected"] is False
    assert body["can_change"] is True
    assert client.get("/config").json()["ai_available"] is False


def test_a_checked_key_is_saved_privately_and_never_sent_back(client):
    r = client.post("/settings/ai", json={"api_key": f"  {KEY} ", "model": "claude-sonnet-5-5"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["connected"] and body["source"] == "app"
    assert body["model"] == "claude-sonnet-5-5"
    assert body["key_hint"] == "…WXYZ"
    assert KEY not in r.text and KEY not in client.get("/settings/ai").text
    assert client.checked == [(KEY, "claude-sonnet-5-5")]

    path = get_settings().data_dir / connection.FILENAME
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    assert client.get("/config").json()["ai_available"] is True

    gateway = shared_gateway(get_settings())
    assert gateway is not None and gateway.provider.model == "claude-sonnet-5-5"

    assert client.delete("/settings/ai").json()["connected"] is False
    assert not path.exists()
    assert shared_gateway(get_settings()) is None


def test_a_rejected_key_is_not_saved(client):
    r = client.post("/settings/ai", json={"api_key": "sk-ant-wrong-key-000000000000"})
    assert r.status_code == 422
    assert "did not accept" in r.json()["detail"]
    assert client.get("/settings/ai").json()["connected"] is False


def test_only_offered_models_are_accepted(client):
    r = client.post("/settings/ai", json={"api_key": KEY, "model": "gpt-4"})
    assert r.status_code == 422


def test_changes_need_the_admin_token(client):
    r = client.post("/settings/ai", json={"api_key": KEY}, headers={"X-AccessLayer-Admin": "wrong"})
    assert r.status_code == 403
    assert (
        client.get("/settings/ai", headers={"X-AccessLayer-Admin": ""}).json()["can_change"]
        is False
    )


def test_without_a_token_only_the_local_computer_may_change_it(monkeypatch):
    monkeypatch.delenv("ACCESSLAYER_ADMIN_TOKEN", raising=False)
    get_settings.cache_clear()
    monkeypatch.setattr(ai_settings, "check_key", lambda *_: None)
    with TestClient(create_app()) as remote:  # TestClient's address is not localhost
        assert remote.post("/settings/ai", json={"api_key": KEY}).status_code == 403
    with TestClient(create_app(), client=("127.0.0.1", 5000)) as local:
        assert local.post("/settings/ai", json={"api_key": KEY}).status_code == 200
        proxied = local.post(
            "/settings/ai", json={"api_key": KEY}, headers={"X-Forwarded-For": "203.0.113.9"}
        )
        assert proxied.status_code == 403
        # The web app's proxy, on the same computer, is still local.
        through_web = local.post(
            "/settings/ai",
            json={"api_key": KEY},
            headers={"X-Forwarded-For": "::ffff:127.0.0.1, ::1"},
        )
        assert through_web.status_code == 200
        spoofed = local.post(
            "/settings/ai",
            json={"api_key": KEY},
            headers={"X-Forwarded-For": "127.0.0.1, 203.0.113.9"},
        )
        assert spoofed.status_code == 403
        standard = local.post(
            "/settings/ai", json={"api_key": KEY}, headers={"Forwarded": 'for="[2001:db8::1]:443"'}
        )
        assert standard.status_code == 403
