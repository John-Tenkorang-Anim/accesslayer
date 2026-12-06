"""Pipeline failures, split by whether retrying could help.

The job queue retries ``TransientError`` with exponential backoff and fails
``PermanentError`` immediately. Messages are shown to users, so they say what
happened and what the person can do, in plain language.
"""

from __future__ import annotations


class PipelineError(Exception):
    code = "pipeline_error"
    retryable = True

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.user_message = message
        if code:
            self.code = code


class PermanentError(PipelineError):
    """Retrying will not help (corrupt file, password protection, too large)."""

    code = "permanent_error"
    retryable = False


class TransientError(PipelineError):
    """Something outside the document failed (storage, a timeout)."""

    code = "transient_error"
    retryable = True
