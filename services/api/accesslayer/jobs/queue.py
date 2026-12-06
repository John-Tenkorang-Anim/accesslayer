"""A durable job queue stored in the database.

Why a table instead of Redis + Celery for v0 (see docs/adr/002-job-queue.md):
one fewer service to run, jobs survive restarts, and state is queryable with
plain SQL. The interface (enqueue / claim / heartbeat / complete / fail) is the
same one a Redis-backed queue would have, so it can be swapped later.

Reliability properties:

* Atomic claim. A worker claims a job with a conditional UPDATE; if two workers
  race, exactly one UPDATE matches.
* Leases. A claimed job carries ``lease_expires_at``. If the worker crashes, the
  lease runs out and another worker reclaims the job.
* Retries with exponential backoff for transient failures, up to
  ``max_attempts``. Permanent failures (a corrupt PDF) fail at once.
* Dead letters. A job that exhausts its attempts stays in FAILED with its error
  code and message, and can be retried manually from the API.
* Idempotency. The pipeline is a pure function of the PDF, and its output
  replaces any previous output, so running a job twice is harmless.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from accesslayer.config import get_settings
from accesslayer.db import RUNNING_STATES, Document, Job, JobState, new_id, utcnow


def enqueue(session: Session, document_id: str) -> Job:
    settings = get_settings()
    job = Job(
        id=new_id("job"),
        document_id=document_id,
        state=JobState.QUEUED,
        max_attempts=settings.job_max_attempts,
        run_after=utcnow(),
        stages_skipped=[],
        timings_ms={},
    )
    session.add(job)
    _sync_document(session, document_id, JobState.QUEUED)
    return job


def _claimable(now: datetime):
    """A job is claimable if it is due, or if its worker's lease has expired."""
    return or_(
        and_(Job.state == JobState.QUEUED, Job.run_after <= now),
        and_(Job.state.in_(RUNNING_STATES), Job.lease_expires_at < now),
    )


def claim_next(session: Session, worker_id: str) -> Job | None:
    """Atomically claim the oldest claimable job, or return None."""
    now = utcnow()
    candidate = session.scalars(
        select(Job.id).where(_claimable(now)).order_by(Job.created_at).limit(1)
    ).first()
    if candidate is None:
        return None

    lease = now + timedelta(seconds=get_settings().job_lease_seconds)
    result = session.execute(
        update(Job)
        .where(Job.id == candidate, _claimable(now))
        .values(
            state=JobState.PARSING,
            locked_by=worker_id,
            lease_expires_at=lease,
            attempts=Job.attempts + 1,
            started_at=now,
            error_code=None,
            error_message=None,
            stages_skipped=[],
            timings_ms={},
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        return None  # another worker won the race
    session.commit()
    job = session.get(Job, candidate)
    session.refresh(job)
    _sync_document(session, job.document_id, JobState.PARSING)
    session.commit()
    return job


def advance(
    session: Session,
    job_id: str,
    state: JobState,
    *,
    worker_id: str,
    finished_stage: str | None,
    duration_ms: float | None,
    skipped: bool = False,
) -> None:
    """Record entering a new stage (or skipping one) and renew the lease."""
    job = session.get(Job, job_id)
    if job is None or job.locked_by != worker_id:
        raise LostLeaseError(job_id)
    if finished_stage and duration_ms is not None:
        job.timings_ms = {**job.timings_ms, finished_stage: round(duration_ms, 1)}
    if skipped:
        job.stages_skipped = [*job.stages_skipped, state.value]
    else:
        job.state = state
        _sync_document(session, job.document_id, state)
    job.lease_expires_at = utcnow() + timedelta(seconds=get_settings().job_lease_seconds)


def complete(session: Session, job_id: str, *, title: str, page_count: int) -> None:
    job = session.get(Job, job_id)
    if job is None:
        return
    job.state = JobState.READY
    job.finished_at = utcnow()
    job.locked_by = None
    job.lease_expires_at = None
    document = session.get(Document, job.document_id)
    if document is not None:
        document.status = JobState.READY
        document.title = title
        document.page_count = page_count


def fail(session: Session, job_id: str, *, code: str, message: str, retryable: bool) -> JobState:
    """Record a failure; requeue with backoff if it may succeed later.

    Returns the job's new state (QUEUED for a scheduled retry, else FAILED).
    """
    job = session.get(Job, job_id)
    if job is None:
        return JobState.FAILED
    settings = get_settings()
    job.error_code = code
    job.error_message = message
    job.retryable = retryable
    job.locked_by = None
    job.lease_expires_at = None

    if retryable and job.attempts < job.max_attempts:
        delay = settings.job_backoff_base_seconds * (2 ** (job.attempts - 1))
        job.state = JobState.QUEUED
        job.run_after = utcnow() + timedelta(seconds=delay)
    else:
        job.state = JobState.FAILED
        job.finished_at = utcnow()
    _sync_document(session, job.document_id, job.state)
    return job.state


def latest_job(session: Session, document_id: str) -> Job | None:
    return session.scalars(
        select(Job).where(Job.document_id == document_id).order_by(Job.created_at.desc()).limit(1)
    ).first()


def _sync_document(session: Session, document_id: str, state: JobState) -> None:
    document = session.get(Document, document_id)
    if document is not None:
        document.status = state


class LostLeaseError(RuntimeError):
    """The job was reclaimed by another worker (our lease expired) or deleted."""
