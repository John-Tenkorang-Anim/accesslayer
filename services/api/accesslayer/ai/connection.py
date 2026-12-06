"""Which AI model AccessLayer uses, and with which key.

There are two ways to connect a model:

* In the app: the person running AccessLayer pastes an Anthropic API key on
  the Settings page. It is checked with Anthropic, then saved in the data
  folder (``ai-connection.json``, readable only by the account running the
  server). It is never sent back to a browser; only its last four characters
  are shown.
* In the environment: ``ACCESSLAYER_MODEL_PROVIDER=anthropic`` with
  ``ANTHROPIC_API_KEY`` (or a profile from ``ant auth login``).

A key saved in the app takes precedence. Removing it falls back to the
environment, if that is set up.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass
from typing import Literal

from accesslayer.config import Settings

log = logging.getLogger(__name__)

FILENAME = "ai-connection.json"

MODELS: dict[str, str] = {
    "claude-opus-5-5": "Claude Opus 5.5 (most capable)",
    "claude-sonnet-5-5": "Claude Sonnet 5.5 (faster, lower cost)",
}
"""Models offered on the Settings page. Both accept the adaptive thinking and
effort settings the provider sends."""


@dataclass(frozen=True)
class Connection:
    provider: Literal["anthropic"]
    model: str
    api_key: str | None
    """None means: let the SDK find credentials in the environment."""
    source: Literal["app", "environment"]

    @property
    def fingerprint(self) -> str:
        """Identifies the connection without revealing the key (for caching clients)."""
        key = hashlib.sha256((self.api_key or "").encode()).hexdigest()[:16]
        return f"{self.source}:{self.provider}:{self.model}:{key}"

    @property
    def key_hint(self) -> str | None:
        return f"…{self.api_key[-4:]}" if self.api_key and len(self.api_key) > 8 else None


def _path(settings: Settings):
    return settings.data_dir / FILENAME


def saved(settings: Settings) -> Connection | None:
    path = _path(settings)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text())
        key, model = data["api_key"], data.get("model") or settings.anthropic_model
    except (OSError, ValueError, KeyError, TypeError):
        log.warning("ignoring an unreadable %s", path)
        return None
    return Connection(provider="anthropic", model=model, api_key=key, source="app")


def current(settings: Settings) -> Connection | None:
    """The connection in use: a key saved in the app, else the environment, else none."""
    connection = saved(settings)
    if connection is not None:
        return connection
    if settings.model_provider == "anthropic":
        return Connection(
            provider="anthropic",
            model=settings.anthropic_model,
            api_key=None,
            source="environment",
        )
    return None


def save(settings: Settings, *, api_key: str, model: str) -> Connection:
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    path = _path(settings)
    tmp = path.with_suffix(".tmp")
    # Create the file readable and writable by its owner only, then swap it in.
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"provider": "anthropic", "api_key": api_key, "model": model}, f)
    os.replace(tmp, path)
    return Connection(provider="anthropic", model=model, api_key=api_key, source="app")


def forget(settings: Settings) -> None:
    _path(settings).unlink(missing_ok=True)
