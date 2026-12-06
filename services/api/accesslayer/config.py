"""Runtime configuration.

Every setting can be overridden with an environment variable prefixed with
``ACCESSLAYER_`` (for example ``ACCESSLAYER_MAX_UPLOAD_MB=100``) or in a ``.env``
file. See ``.env.example`` at the repository root for the full list.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ACCESSLAYER_",
        env_file=(REPO_ROOT / ".env", ".env"),
        extra="ignore",
    )

    # --- Storage -----------------------------------------------------------
    data_dir: Path = REPO_ROOT / ".data"
    """Where uploaded PDFs and generated artifacts live (never commit this)."""

    database_url: str | None = None
    """SQLAlchemy URL. Defaults to a SQLite file inside ``data_dir``.
    Use ``postgresql+psycopg://user:pass@host/db`` for PostgreSQL."""

    # --- Upload limits -----------------------------------------------------
    max_upload_mb: int = 50
    max_pages: int = 1500
    """Books converted from EPUB can be long; 1500 letter pages is a long novel."""

    # --- Jobs --------------------------------------------------------------
    embedded_worker: bool = True
    """Run a worker thread inside the API process (handy for local dev).
    Set to false when running ``accesslayer-worker`` separately."""

    job_max_attempts: int = 3
    job_lease_seconds: int = 300
    """If a worker dies mid-job, another worker may reclaim it after this."""

    job_backoff_base_seconds: float = 5.0
    worker_poll_seconds: float = 1.0

    # --- AI ----------------------------------------------------------------
    model_provider: Literal["none", "anthropic"] = "none"
    """AI is off unless explicitly enabled: documents may be private, and
    sending them to a hosted model is a decision the operator makes."""

    anthropic_model: str = "claude-opus-5-5"
    model_effort: Literal["low", "medium", "high", "xhigh", "max"] = "high"
    ai_max_figures_per_document: int = 40
    ai_max_equations_per_document: int = 60
    ai_concurrency: int = 4
    ai_web_search: bool = True
    """Let "Ask about this paper" search the web for background (the reader still opts in)."""

    admin_token: str | None = None
    """Needed to connect or remove an AI key from another computer. Without it,
    only someone on the computer running the API (localhost) can."""

    # --- Accounts ----------------------------------------------------------
    allow_signup: bool = True
    """Anyone may create an account. Set to false for a private server, and
    create accounts with ``accesslayer-user create EMAIL``."""
    session_days: int = 30
    """How long a sign-in lasts."""
    cookie_secure: bool | None = None
    """Send the sign-in cookie over HTTPS only. None: decide by the request
    (on behind an HTTPS proxy such as Vercel or Render, off on http://localhost)."""
    # --- HTTP --------------------------------------------------------------
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    web_url: str = "http://localhost:3000"
    """Where the reader (web app) runs; the API's front page links to it."""

    @property
    def resolved_database_url(self) -> str:
        return self.database_url or f"sqlite:///{self.data_dir / 'accesslayer.db'}"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
