"""HTTP endpoints.

GET    /health                                  liveness check
GET    /config                                  limits and whether AI is available
POST   /documents                               upload a PDF (returns 202 at once)
POST   /documents/example                       open the bundled sample paper (labeled as a sample)
GET    /documents                               list the signed-in account's documents
GET    /documents/{id}                          status, stages, errors
GET    /documents/{id}/semantic                 the Semantic IR (when READY)
GET    /documents/{id}/original                 the uploaded PDF
GET    /documents/{id}/pages/{n}/image          render (part of) an original page
POST   /documents/{id}/feedback                 feedback on one element
POST   /documents/{id}/retry                    retry a failed conversion
DELETE /documents/{id}                          delete the document and everything derived

Everything under /documents needs a signed-in account (see accounts.py), and
a document is only visible to the account that uploaded it.
"""

from __future__ import annotations

import hashlib
import html
import re
from pathlib import Path
from typing import Annotated

import pymupdf
from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from accesslayer import auth
from accesslayer.ai import connection
from accesslayer.api.schemas import (
    DocumentDetail,
    DocumentSummary,
    FeedbackIn,
    ServerConfig,
)
from accesslayer.config import Settings, get_settings
from accesslayer.db import (
    Annotation,
    Document,
    Feedback,
    Job,
    JobState,
    Prediction,
    User,
    new_id,
    session_scope,
)
from accesslayer.ir.schema import SCHEMA_VERSION, SemanticDocument
from accesslayer.jobs import queue
from accesslayer.pipeline.errors import PermanentError
from accesslayer.pipeline.figure_export import EXPORT_VERSION, ExportedFigure, export_figure
from accesslayer.pipeline.formats import detect_format, to_pdf
from accesslayer.storage import (
    Storage,
    document_prefix,
    figure_key,
    get_storage,
    original_key,
    semantic_key,
    source_key,
)

router = APIRouter()

_DOC_ID = re.compile(r"^doc_[0-9a-f]{20}$")
_READ_CHUNK = 1024 * 1024
MAX_RENDER_PIXELS = 4_000_000


def db_session():
    with session_scope() as session:
        yield session


# scope="function": commit before the response goes out. With the default
# ("request"), FastAPI sends the response first and commits after, so a client
# that acts on it at once (a new sign-in, an upload, a delete) can find the
# change not saved yet.
SessionDep = Annotated[Session, Depends(db_session, scope="function")]
SettingsDep = Annotated[Settings, Depends(get_settings)]
StorageDep = Annotated[Storage, Depends(get_storage)]


def current_user(
    session: SessionDep,
    token: Annotated[str | None, Cookie(alias=auth.COOKIE)] = None,
) -> User:
    """The signed-in account; anything about documents needs one."""
    user = auth.user_for_token(session, token)
    if user is None:
        raise HTTPException(status_code=401, detail="Sign in to see your documents.")
    return user


UserDep = Annotated[User, Depends(current_user)]


def _problem(status_code: int, message: str) -> HTTPException:
    """Errors carry a sentence a person can act on, shown as-is in the web app."""
    return HTTPException(status_code=status_code, detail=message)


def _get_document(session: Session, document_id: str, user: User) -> Document:
    """The document, if it is this account's. Someone else's is reported as not found,
    so its existence is not revealed either."""
    if not _DOC_ID.match(document_id):
        raise _problem(404, "We couldn't find that document.")
    document = session.get(Document, document_id)
    if document is None or document.owner_id != user.id:
        raise _problem(404, "We couldn't find that document. It may have been deleted.")
    return document


# --- Meta ------------------------------------------------------------------------


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def index(settings: SettingsDep) -> str:
    """People who open the API address in a browser get pointed to the app."""
    web = html.escape(settings.web_url)
    return f"""<!DOCTYPE html>
<html lang="en">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>AccessLayer API</title>
<style>body{{font:1.1rem/1.6 system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem}}
a{{color:#0b4fc4}}</style></head>
<body><main>
<h1>This is the AccessLayer API</h1>
<p>The API is running. It is the server the reader talks to, so there is nothing to read here.</p>
<p><a href="{web}">Open AccessLayer</a> to upload and read documents.</p>
<p>For developers: <a href="/docs">interactive API documentation</a> and
<a href="/health">health check</a>.</p>
</main></body></html>"""


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/config", response_model=ServerConfig)
def config(settings: SettingsDep) -> ServerConfig:
    connected = connection.current(settings) is not None
    return ServerConfig(
        ai_available=connected,
        ai_provider="Anthropic (Claude)" if connected else None,
        web_search=connected and settings.ai_web_search,
        max_upload_mb=settings.max_upload_mb,
        max_pages=settings.max_pages,
        allow_signup=settings.allow_signup,
    )


# --- Documents ---------------------------------------------------------------------


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED, response_model=DocumentDetail)
async def upload_document(
    session: SessionDep,
    user: UserDep,
    settings: SettingsDep,
    storage: StorageDep,
    file: Annotated[UploadFile, File(description="A PDF, e-book (EPUB, MOBI, FB2), XPS or text")],
    use_ai: Annotated[bool, Form()] = False,
) -> JSONResponse:
    filename = (file.filename or "document.pdf").strip()[:255]

    data = bytearray()
    while chunk := await file.read(_READ_CHUNK):
        data.extend(chunk)
        if len(data) > settings.max_upload_bytes:
            raise _problem(
                413, f"This file is larger than {settings.max_upload_mb} MB, the upload limit."
            )
    if not data:
        raise _problem(422, "This file is empty. Please choose another file.")
    kind = detect_format(filename, bytes(data))
    if kind is None:
        raise _problem(
            415,
            "AccessLayer can read PDF, EPUB, MOBI, FictionBook, XPS and plain-text files. "
            "This file doesn't look like any of those.",
        )
    try:
        pdf_bytes = await run_in_threadpool(to_pdf, bytes(data), kind)
    except PermanentError as exc:
        raise _problem(422, str(exc)) from exc

    document = Document(
        id=new_id("doc"),
        filename=filename,
        size_bytes=len(data),
        owner_id=user.id,
        sha256=hashlib.sha256(data).hexdigest(),
        ai_enabled=use_ai and connection.current(settings) is not None,
        status=JobState.QUEUED,
    )
    storage.put(original_key(document.id), pdf_bytes)
    if kind != "pdf":
        storage.put(source_key(document.id, kind), bytes(data))
    session.add(document)
    session.flush()
    job = queue.enqueue(session, document.id)
    session.flush()

    body = DocumentDetail.build(document, job)
    return JSONResponse(
        status_code=202,
        content=body.model_dump(mode="json"),
        headers={"Location": f"/documents/{document.id}"},
    )


EXAMPLE_FILENAME = "Sample paper (generated example).pdf"
_EXAMPLE_PDF = Path(__file__).resolve().parent.parent / "examples" / "sample-paper.pdf"


@router.post(
    "/documents/example", status_code=status.HTTP_202_ACCEPTED, response_model=DocumentDetail
)
def open_example(session: SessionDep, user: UserDep, storage: StorageDep) -> JSONResponse:
    """Add the bundled sample paper, so people can try the reader without a file of their own.

    It is a short, generated two-column paper (the one the benchmark uses), and
    its name says it is a sample. Opening it twice reuses the first copy.
    """
    data = _EXAMPLE_PDF.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    existing = session.scalar(
        select(Document).where(
            Document.sha256 == digest,
            Document.filename == EXAMPLE_FILENAME,
            Document.owner_id == user.id,
        )
    )
    if existing is not None:
        return JSONResponse(
            status_code=202,
            content=DocumentDetail.build(
                existing, queue.latest_job(session, existing.id)
            ).model_dump(mode="json"),
            headers={"Location": f"/documents/{existing.id}"},
        )
    document = Document(
        id=new_id("doc"),
        filename=EXAMPLE_FILENAME,
        owner_id=user.id,
        size_bytes=len(data),
        sha256=digest,
        ai_enabled=False,
        status=JobState.QUEUED,
    )
    storage.put(original_key(document.id), data)
    session.add(document)
    session.flush()
    job = queue.enqueue(session, document.id)
    session.flush()
    return JSONResponse(
        status_code=202,
        content=DocumentDetail.build(document, job).model_dump(mode="json"),
        headers={"Location": f"/documents/{document.id}"},
    )


@router.get("/documents", response_model=list[DocumentSummary])
def list_documents(session: SessionDep, user: UserDep) -> list[DocumentSummary]:
    documents = session.scalars(
        select(Document).where(Document.owner_id == user.id).order_by(Document.created_at.desc())
    ).all()
    return [DocumentSummary.of(d) for d in documents]


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, session: SessionDep, user: UserDep) -> DocumentDetail:
    document = _get_document(session, document_id, user)
    return DocumentDetail.build(document, queue.latest_job(session, document.id))


@router.get("/documents/{document_id}/semantic", response_model=SemanticDocument)
def get_semantic(
    document_id: str, session: SessionDep, user: UserDep, storage: StorageDep
) -> Response:
    document = _get_document(session, document_id, user)
    if document.status != JobState.READY or not storage.exists(semantic_key(document.id)):
        raise _problem(409, "This document is not ready yet.")
    # Stored already validated; serve the bytes without re-parsing.
    return Response(storage.get(semantic_key(document.id)), media_type="application/json")


@router.get("/documents/{document_id}/original")
def get_original(
    document_id: str, session: SessionDep, user: UserDep, storage: StorageDep
) -> Response:
    document = _get_document(session, document_id, user)
    safe_name = re.sub(r"[^\w .()-]", "_", document.filename) or "document.pdf"
    return Response(
        storage.get(original_key(document.id)),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{safe_name}"',
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get("/documents/{document_id}/pages/{page}/image")
def get_page_image(
    document_id: str,
    page: int,
    session: SessionDep,
    user: UserDep,
    storage: StorageDep,
    x0: Annotated[float | None, Query()] = None,
    y0: Annotated[float | None, Query()] = None,
    x1: Annotated[float | None, Query()] = None,
    y1: Annotated[float | None, Query()] = None,
    scale: Annotated[float, Query(gt=0, le=4)] = 2.0,
) -> Response:
    """Render a page, or a region of it, from the original PDF ("view original")."""
    document = _get_document(session, document_id, user)
    pdf = pymupdf.open(stream=storage.get(original_key(document.id)), filetype="pdf")
    try:
        if not 1 <= page <= pdf.page_count:
            raise _problem(404, f"This document has no page {page}.")
        pdf_page = pdf[page - 1]
        clip = pdf_page.rect
        if None not in (x0, y0, x1, y1):
            clip = pymupdf.Rect(x0 - 6, y0 - 6, x1 + 6, y1 + 6) & pdf_page.rect
            if clip.is_empty:
                raise _problem(422, "That region is outside the page.")
        # Keep renders bounded no matter what scale is requested.
        scale = min(scale, (MAX_RENDER_PIXELS / max(clip.width * clip.height, 1)) ** 0.5)
        png = pdf_page.get_pixmap(clip=clip, matrix=pymupdf.Matrix(scale, scale)).tobytes("png")
    finally:
        pdf.close()
    return Response(
        png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400"}
    )


_FIGURE_TYPES = {
    "svg": "image/svg+xml",
    "png": "image/png",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}
_NODE_ID = re.compile(r"^n\d{1,7}$")


# HEAD too: the web app asks for the type without downloading the figure.
@router.api_route("/documents/{document_id}/figures/{node_id}", methods=["GET", "HEAD"])
def get_figure(
    document_id: str, node_id: str, session: SessionDep, user: UserDep, storage: StorageDep
) -> Response:
    """The figure itself: SVG for drawings, the original file for pictures.

    Falls back to a rendered image only when the figure cannot be cut out.
    Exports are cached next to the document and deleted with it.
    """
    document = _get_document(session, document_id, user)
    if not _NODE_ID.match(node_id):
        raise _problem(404, "We couldn't find that figure.")
    headers = {
        "Cache-Control": "private, max-age=86400",
        # SVG is a document format: never let one run scripts or load anything.
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; img-src data:",
        "X-Content-Type-Options": "nosniff",
    }
    for ext, media in _FIGURE_TYPES.items():
        key = figure_key(document.id, node_id, ext, EXPORT_VERSION)
        if storage.exists(key):
            return Response(storage.get(key), media_type=media, headers=headers)

    if not storage.exists(semantic_key(document.id)):
        raise _problem(409, "This document is not ready yet.")
    ir = SemanticDocument.model_validate_json(storage.get(semantic_key(document.id)))
    node = next((n for n in ir.nodes if n.id == node_id and n.type == "figure"), None)
    if node is None or not node.region_detected or not node.source:
        raise _problem(404, "We couldn't find that figure.")
    source = node.source[0]
    bbox = (source.bbox.x0, source.bbox.y0, source.bbox.x1, source.bbox.y1)

    pdf = pymupdf.open(stream=storage.get(original_key(document.id)), filetype="pdf")
    try:
        exported = export_figure(pdf, source.page, bbox)
        if exported is None:
            clip = pymupdf.Rect(bbox) & pdf[source.page - 1].rect
            scale = min(3.0, (MAX_RENDER_PIXELS / max(clip.width * clip.height, 1)) ** 0.5)
            png = pdf[source.page - 1].get_pixmap(clip=clip, matrix=pymupdf.Matrix(scale, scale))
            exported = ExportedFigure(png.tobytes("png"), "image/png")
    finally:
        pdf.close()

    ext = next(e for e, m in _FIGURE_TYPES.items() if m == exported.media_type)
    storage.put(figure_key(document.id, node_id, ext, EXPORT_VERSION), exported.data)
    return Response(exported.data, media_type=exported.media_type, headers=headers)


@router.post("/documents/{document_id}/feedback", status_code=201)
def post_feedback(
    document_id: str, body: FeedbackIn, session: SessionDep, user: UserDep, storage: StorageDep
) -> dict[str, str]:
    document = _get_document(session, document_id, user)
    if not storage.exists(semantic_key(document.id)):
        raise _problem(409, "This document is not ready yet.")
    ir = SemanticDocument.model_validate_json(storage.get(semantic_key(document.id)))
    node = next((n for n in ir.nodes if n.id == body.node_id), None)
    if node is None:
        raise _problem(404, "That part of the document no longer exists.")

    generated = getattr(node, "description", None) or getattr(node, "explanation", None)
    feedback_id = new_id("fb")
    session.add(
        Feedback(
            id=feedback_id,
            document_id=document.id,
            node_id=node.id,
            node_type=node.type,
            rating=body.rating,
            problems=list(body.problems),
            comment=(body.comment or "").strip() or None,
            prediction_id=generated.prediction_id if generated else None,
            ir_schema_version=SCHEMA_VERSION,
        )
    )
    return {"id": feedback_id, "message": "Thank you. Your feedback was saved."}


@router.post("/documents/{document_id}/retry", status_code=202, response_model=DocumentDetail)
def retry_document(document_id: str, session: SessionDep, user: UserDep) -> DocumentDetail:
    document = _get_document(session, document_id, user)
    current = queue.latest_job(session, document.id)
    if current is not None and not current.state.is_terminal:
        raise _problem(409, "This document is already being converted.")
    job = queue.enqueue(session, document.id)
    session.flush()
    return DocumentDetail.build(document, job)


@router.delete("/documents/{document_id}", status_code=204)
def delete_document(
    document_id: str, session: SessionDep, user: UserDep, storage: StorageDep
) -> Response:
    """Delete the PDF, the IR, jobs, AI predictions, notes and feedback. Nothing is kept."""
    document = _get_document(session, document_id, user)
    for model in (Annotation, Feedback, Prediction, Job):
        session.execute(delete(model).where(model.document_id == document.id))
    session.delete(document)
    session.flush()
    storage.delete_prefix(document_prefix(document.id))
    return Response(status_code=204)
