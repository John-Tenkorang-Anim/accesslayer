"""Shared test setup: every test gets a fresh data directory and database."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))  # make pdf_factory importable


def _clear_caches() -> None:
    from accesslayer import config, db

    config.get_settings.cache_clear()
    db.get_engine.cache_clear()
    db._session_factory.cache_clear()


@pytest.fixture(autouse=True)
def isolated_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("ACCESSLAYER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("ACCESSLAYER_EMBEDDED_WORKER", "false")
    monkeypatch.setenv("ACCESSLAYER_MODEL_PROVIDER", "none")
    monkeypatch.setenv("ACCESSLAYER_JOB_BACKOFF_BASE_SECONDS", "0")
    monkeypatch.delenv("ACCESSLAYER_DATABASE_URL", raising=False)
    _clear_caches()

    from accesslayer.db import init_db

    init_db()
    yield
    from accesslayer.db import get_engine

    get_engine().dispose()
    _clear_caches()
