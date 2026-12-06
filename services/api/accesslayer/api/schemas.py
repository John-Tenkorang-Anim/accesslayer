"""Request and response bodies of the HTTP API."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_serializer

from accesslayer.db import Document, Job, JobState

# Stages shown to users, in pipeline order, with plain-language labels.
STAGES: list[tuple[JobState, str]] = [
    (JobState.PARSING, "Reading the document"),
    (JobState.OCR, "Recognizing text in scanned pages"),
    (JobState.LAYOUT, "Finding columns, tables and figures"),
    (JobState.SEMANTIC_PROCESSING, "Recovering headings, lists, figures and equations"),
    (JobState.VALIDATING, "Checking the structure"),
]


class StageView(BaseModel):
    key: str
    label: str
    state: Literal["pending", "current", "done", "skipped", "stopped"]


class ErrorView(BaseModel):
    code: str
    message: str
    retryable: bool
    will_retry: bool


class DocumentSummary(BaseModel):
    id: str
    filename: str
    title: str | None
    status: JobState
    page_count: int | None
    ai_enabled: bool
    created_at: datetime

    @field_serializer("created_at")
    def _utc(self, value: datetime) -> str:
        return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()

    @classmethod
    def of(cls, doc: Document) -> DocumentSummary:
        return cls(
            id=doc.id,
            filename=doc.filename,
            title=doc.title,
            status=doc.status,
            page_count=doc.page_count,
            ai_enabled=doc.ai_enabled,
            created_at=doc.created_at,
        )


class DocumentDetail(DocumentSummary):
    stages: list[StageView]
    error: ErrorView | None = None
    attempts: int = 0
    timings_ms: dict[str, float] = Field(default_factory=dict)

    @classmethod
    def build(cls, doc: Document, job: Job | None) -> DocumentDetail:
        summary = DocumentSummary.of(doc).model_dump()
        error = None
        if job is not None and job.error_code:
            error = ErrorView(
                code=job.error_code,
                message=job.error_message or "",
                retryable=job.retryable,
                will_retry=job.state == JobState.QUEUED,
            )
        return cls(
            **summary,
            stages=_stages(job),
            error=error,
            attempts=job.attempts if job else 0,
            timings_ms=dict(job.timings_ms or {}) if job else {},
        )


def _stages(job: Job | None) -> list[StageView]:
    """Derive each stage's display state from the job's real progress."""
    views: list[StageView] = []
    state = job.state if job else JobState.QUEUED
    skipped = set(job.stages_skipped or []) if job else set()
    finished = set((job.timings_ms or {}).keys()) if job else set()
    stopped_marked = False

    for stage, label in STAGES:
        if stage.value in skipped:
            display = "skipped"
        elif state == JobState.READY or stage.value in finished:
            display = "done"
        elif state == stage:
            display = "current"
        elif state == JobState.FAILED and not stopped_marked:
            display, stopped_marked = "stopped", True
        else:
            display = "pending"
        views.append(StageView(key=stage.value, label=label, state=display))
    return views


class FeedbackIn(BaseModel):
    node_id: str = Field(max_length=40)
    rating: Literal["useful", "partially", "not_useful"]
    problems: list[Literal["incorrect", "missing_information", "too_verbose", "other"]] = Field(
        default_factory=list, max_length=4
    )
    comment: str | None = Field(default=None, max_length=2000)


class ServerConfig(BaseModel):
    ai_available: bool
    ai_provider: str | None
    web_search: bool = False
    max_upload_mb: int
    max_pages: int
    allow_signup: bool = True
