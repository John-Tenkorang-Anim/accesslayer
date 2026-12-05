"""Object storage for original PDFs and generated artifacts.

The rest of the code only uses the ``Storage`` protocol, so swapping the local
filesystem for MinIO/S3 later means adding one class, not touching callers.

Layout (keys are relative paths):

    documents/<document_id>/original.pdf
    documents/<document_id>/semantic.json
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Protocol

from accesslayer.config import get_settings


class Storage(Protocol):
    def put(self, key: str, data: bytes) -> None: ...
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def path(self, key: str) -> Path: ...
    def delete_prefix(self, prefix: str) -> None: ...


class LocalStorage:
    """Stores objects as files under a root directory."""

    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root):
            raise ValueError(f"Storage key escapes the storage root: {key!r}")
        return target

    def put(self, key: str, data: bytes) -> None:
        """Atomic write: readers never see a half-written file."""
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, target)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def get(self, key: str) -> bytes:
        return self.path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def delete_prefix(self, prefix: str) -> None:
        target = self.path(prefix)
        if target.is_dir():
            shutil.rmtree(target)
        elif target.exists():
            target.unlink()


def original_key(document_id: str) -> str:
    return f"documents/{document_id}/original.pdf"


def source_key(document_id: str, ext: str) -> str:
    """The file as uploaded, when it was converted to PDF (an EPUB, a text file...)."""
    return f"documents/{document_id}/source.{ext}"


def semantic_key(document_id: str) -> str:
    return f"documents/{document_id}/semantic.json"


def figure_key(document_id: str, node_id: str, ext: str, version: int = 1) -> str:
    return f"documents/{document_id}/figures/{node_id}.v{version}.{ext}"


def document_prefix(document_id: str) -> str:
    return f"documents/{document_id}"


def get_storage() -> Storage:
    return LocalStorage(get_settings().data_dir / "objects")
