"""The worker: claims jobs and runs the pipeline.

Run standalone:    accesslayer-worker      (or: python -m accesslayer.jobs.worker)
Or embedded:       the API starts one in a background thread when
                   ACCESSLAYER_EMBEDDED_WORKER=true (the default for local dev).
"""

from __future__ import annotations

import logging
import os
import signal
import socket
import threading
import time

from accesslayer.ai.enrich import AIEnricher
from accesslayer.ai.gateway import shared_gateway
from accesslayer.config import get_settings
from accesslayer.db import Document, Job, JobState, init_db, session_scope
from accesslayer.ir.validate import IRIntegrityError
from accesslayer.jobs import queue
from accesslayer.logging_setup import configure_logging
from accesslayer.pipeline import run_pipeline
from accesslayer.pipeline.errors import PipelineError
from accesslayer.storage import Storage, get_storage, original_key, semantic_key

log = logging.getLogger(__name__)


class JobProgress:
    """Bridges the pipeline's progress callbacks to the job table."""

    def __init__(self, job_id: str, worker_id: str) -> None:
        self.job_id = job_id
        self.worker_id = worker_id
        self._stage: JobState | None = None
        self._started = time.perf_counter()

    def enter(self, state: JobState) -> None:
        finished, duration = self._finish_current()
        with session_scope() as session:
            queue.advance(
                session,
                self.job_id,
                state,
                worker_id=self.worker_id,
                finished_stage=finished,
                duration_ms=duration,
            )
        self._stage, self._started = state, time.perf_counter()
        log.info("job %s -> %s", self.job_id, state.value)

    def skip(self, state: JobState) -> None:
        with session_scope() as session:
            queue.advance(
                session,
                self.job_id,
                state,
                worker_id=self.worker_id,
                finished_stage=None,
                duration_ms=None,
                skipped=True,
            )

    def finish(self) -> None:
        finished, duration = self._finish_current()
        if finished:
            with session_scope() as session:
                job = session.get(Job, self.job_id)
                if job is not None:
                    job.timings_ms = {**job.timings_ms, finished: round(duration, 1)}

    def _finish_current(self) -> tuple[str | None, float | None]:
        if self._stage is None:
            return None, None
        return self._stage.value, (time.perf_counter() - self._started) * 1000


class Worker:
    def __init__(self, storage: Storage | None = None, worker_id: str | None = None) -> None:
        self.settings = get_settings()
        self.storage = storage or get_storage()
        self.worker_id = (
            worker_id or f"{socket.gethostname()}:{os.getpid()}:{threading.get_ident()}"
        )
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def run_forever(self) -> None:
        log.info("worker %s started", self.worker_id)
        while not self._stop.is_set():
            try:
                worked = self.run_once()
            except Exception:  # keep the worker alive; the job itself records failures
                log.exception("worker loop error")
                worked = False
            if not worked:
                self._stop.wait(self.settings.worker_poll_seconds)
        log.info("worker %s stopped", self.worker_id)

    def run_once(self) -> bool:
        """Claim and process one job. Returns False if there was nothing to do."""
        with session_scope() as session:
            job = queue.claim_next(session, self.worker_id)
            if job is None:
                return False
            job_id = job.id
            document = session.get(Document, job.document_id)
            if document is None:
                return True
            document_id, filename, ai_enabled = document.id, document.filename, document.ai_enabled

        self._process(job_id, document_id, filename, ai_enabled)
        return True

    def _process(self, job_id: str, document_id: str, filename: str, ai_enabled: bool) -> None:
        progress = JobProgress(job_id, self.worker_id)
        started = time.perf_counter()
        try:
            pdf_bytes = self.storage.get(original_key(document_id))
            enricher = None
            # Looked up per job, so a model connected in the app is used at once.
            gateway = shared_gateway(self.settings) if ai_enabled else None
            if gateway is not None:
                enricher = AIEnricher(
                    gateway,
                    max_figures=self.settings.ai_max_figures_per_document,
                    max_equations=self.settings.ai_max_equations_per_document,
                    concurrency=self.settings.ai_concurrency,
                )
            document = run_pipeline(
                document_id=document_id,
                pdf_bytes=pdf_bytes,
                filename=filename,
                max_pages=self.settings.max_pages,
                progress=progress,
                enricher=enricher,
            )
            with session_scope() as session:
                # The document may have been deleted (or the job reclaimed) while we worked;
                # never write output for a document that no longer exists.
                job = session.get(Job, job_id)
                if job is None or job.locked_by != self.worker_id:
                    raise queue.LostLeaseError(job_id)
            self.storage.put(semantic_key(document_id), document.model_dump_json().encode())
            progress.finish()
            with session_scope() as session:
                queue.complete(
                    session, job_id, title=document.title, page_count=document.page_count
                )
            log.info("job %s ready in %.1fs", job_id, time.perf_counter() - started)

        except queue.LostLeaseError:
            log.warning("job %s: lease lost (reclaimed or deleted); abandoning", job_id)
        except PipelineError as exc:
            self._fail(job_id, exc.code, exc.user_message, exc.retryable)
        except IRIntegrityError as exc:
            log.error("job %s produced an invalid IR: %s", job_id, exc)
            self._fail(job_id, "invalid_ir", _INTERNAL_MESSAGE, retryable=False)
        except FileNotFoundError:
            self._fail(
                job_id,
                "original_missing",
                "The uploaded file could not be found. Please upload it again.",
                retryable=False,
            )
        except Exception:
            log.exception("job %s crashed", job_id)
            self._fail(job_id, "internal_error", _INTERNAL_MESSAGE, retryable=True)

    def _fail(self, job_id: str, code: str, message: str, retryable: bool) -> None:
        with session_scope() as session:
            state = queue.fail(session, job_id, code=code, message=message, retryable=retryable)
        log.info("job %s failed (%s), now %s", job_id, code, state.value)


_INTERNAL_MESSAGE = (
    "Something went wrong on our side while converting this document. "
    "You can try again; if it keeps failing, the document may use a layout "
    "AccessLayer does not support yet."
)


def start_embedded_worker() -> Worker:
    worker = Worker()
    threading.Thread(target=worker.run_forever, name="accesslayer-worker", daemon=True).start()
    return worker


def main() -> None:
    configure_logging()
    init_db()
    worker = Worker()
    signal.signal(signal.SIGTERM, lambda *_: worker.stop())
    signal.signal(signal.SIGINT, lambda *_: worker.stop())
    worker.run_forever()


if __name__ == "__main__":
    main()
