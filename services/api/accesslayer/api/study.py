"""Study tools: the reader's own layer on top of a document.

    GET    /documents/{id}/annotations          highlights and notes (start == end == 0:
                                                a note on a passage, with nothing highlighted)
    POST   /documents/{id}/annotations
    PATCH  /documents/{id}/annotations/{aid}    change the note or color
    DELETE /documents/{id}/annotations/{aid}

    POST   /documents/{id}/explain              a passage (or the whole paper) at a reading level
    POST   /documents/{id}/ask                  a question about the paper (web search optional)
    POST   /documents/{id}/practice             practice questions on the paper or one section
    POST   /figures/find                        find a figure from a description, across documents

Explain and ask send text to the configured AI provider, so they only work
when the operator has enabled one, and only when a reader asks: each request
is one deliberate click. Nothing is sent in the background.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from accesslayer.ai.gateway import ModelGateway, StudyResult, shared_gateway
from accesslayer.ai.types import (
    AskRequest,
    ChatTurn,
    ExplainRequest,
    FindFigureRequest,
    ModelUnavailable,
    PracticeRequest,
    ReadingLevel,
)
from accesslayer.api.routes import (
    SessionDep,
    SettingsDep,
    StorageDep,
    UserDep,
    _get_document,
    _problem,
)
from accesslayer.config import Settings
from accesslayer.db import Annotation, Document, JobState, new_id, utcnow
from accesslayer.ir.schema import Figure, SemanticDocument
from accesslayer.ir.text import document_text, node_text, section_context, study_passages
from accesslayer.storage import Storage, semantic_key

router = APIRouter()

Color = Literal["yellow", "green", "blue", "pink", "purple"]

# --- Dependencies -------------------------------------------------------------------


def get_gateway(settings: SettingsDep) -> ModelGateway | None:
    return shared_gateway(settings)


GatewayDep = Annotated[ModelGateway | None, Depends(get_gateway)]


def _require_ai(gateway: ModelGateway | None) -> ModelGateway:
    if gateway is None:
        raise _problem(
            503,
            "AI help is off: no model is connected. The person running AccessLayer can "
            "connect one on the Settings page.",
        )
    return gateway


def _load_ir(document: Document, storage: Storage) -> SemanticDocument:
    if document.status != JobState.READY or not storage.exists(semantic_key(document.id)):
        raise _problem(409, "This document is not ready yet.")
    return SemanticDocument.model_validate_json(storage.get(semantic_key(document.id)))


# --- Annotations --------------------------------------------------------------------


class AnnotationIn(BaseModel):
    node_id: str = Field(max_length=40)
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    quote: str = Field(max_length=10_000)
    color: Color = "yellow"
    note: str | None = Field(default=None, max_length=10_000)


class AnnotationPatch(BaseModel):
    color: Color | None = None
    note: str | None = Field(default=None, max_length=10_000)


class AnnotationView(BaseModel):
    id: str
    node_id: str
    start: int
    end: int
    quote: str
    color: str
    note: str | None
    created_at: str

    @classmethod
    def of(cls, a: Annotation) -> AnnotationView:
        return cls(
            id=a.id,
            node_id=a.node_id,
            start=a.start,
            end=a.end,
            quote=a.quote,
            color=a.color,
            note=a.note,
            created_at=a.created_at.isoformat(),
        )


@router.get("/documents/{document_id}/annotations", response_model=list[AnnotationView])
def list_annotations(document_id: str, session: SessionDep, user: UserDep) -> list[AnnotationView]:
    document = _get_document(session, document_id, user)
    rows = session.scalars(
        select(Annotation)
        .where(Annotation.document_id == document.id)
        .order_by(Annotation.created_at)
    )
    return [AnnotationView.of(a) for a in rows]


@router.post("/documents/{document_id}/annotations", status_code=201, response_model=AnnotationView)
def create_annotation(
    document_id: str, body: AnnotationIn, session: SessionDep, user: UserDep, storage: StorageDep
) -> AnnotationView:
    document = _get_document(session, document_id, user)
    ir = _load_ir(document, storage)
    node = next((n for n in ir.nodes if n.id == body.node_id), None)
    if node is None:
        raise _problem(422, "That passage is not part of this document.")
    text = node_text(node)
    note = (body.note or "").strip() or None
    pinned = body.start == body.end == 0
    if pinned and note is None:
        raise _problem(422, "Write a note first.")
    if not pinned and (body.end <= body.start or body.end > len(text)):
        raise _problem(422, "The selected text could not be found in that passage.")

    annotation = Annotation(
        id=new_id("ann"),
        document_id=document.id,
        node_id=body.node_id,
        start=body.start,
        end=body.end,
        # Trust the document, not the client. A note pinned to a passage (an
        # empty range) keeps the passage's opening words, to show what it is about.
        quote=text[:200] if pinned else text[body.start : body.end],
        color=body.color,
        note=note,
    )
    session.add(annotation)
    session.flush()
    return AnnotationView.of(annotation)


@router.patch("/documents/{document_id}/annotations/{annotation_id}", response_model=AnnotationView)
def update_annotation(
    document_id: str, annotation_id: str, body: AnnotationPatch, session: SessionDep, user: UserDep
) -> AnnotationView:
    annotation = _get_annotation(session, document_id, annotation_id, user)
    if body.color is not None:
        annotation.color = body.color
    if "note" in body.model_fields_set:
        annotation.note = (body.note or "").strip() or None
    annotation.updated_at = utcnow()
    session.flush()
    return AnnotationView.of(annotation)


@router.delete("/documents/{document_id}/annotations/{annotation_id}", status_code=204)
def delete_annotation(
    document_id: str, annotation_id: str, session: SessionDep, user: UserDep
) -> Response:
    session.delete(_get_annotation(session, document_id, annotation_id, user))
    return Response(status_code=204)


def _get_annotation(session, document_id: str, annotation_id: str, user) -> Annotation:
    document = _get_document(session, document_id, user)
    annotation = session.get(Annotation, annotation_id)
    if annotation is None or annotation.document_id != document.id:
        raise _problem(404, "That note no longer exists.")
    return annotation


# --- Explain and ask -------------------------------------------------------------------


class ExplainIn(BaseModel):
    level: ReadingLevel = "grade5"
    node_id: str | None = Field(
        default=None, max_length=40, description="Omit to summarize the whole paper."
    )
    quote: str | None = Field(
        default=None, max_length=4_000, description="A selection inside the node to explain."
    )


class TurnIn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=8_000)


class AskIn(BaseModel):
    question: str = Field(min_length=1, max_length=2_000)
    level: ReadingLevel = "high_school"
    node_id: str | None = Field(default=None, max_length=40)
    quote: str | None = Field(default=None, max_length=4_000)
    history: list[TurnIn] = Field(default_factory=list, max_length=12)
    web_search: bool = False


_UNAVAILABLE = "The AI could not answer right now. Please try again in a moment."


@contextmanager
def _explain_unavailable():
    """Show why the model can't be used (no credit, a revoked key), not a generic retry."""
    try:
        yield
    except ModelUnavailable as exc:
        raise _problem(503, str(exc)) from exc


@router.post("/documents/{document_id}/explain", response_model=StudyResult)
def explain(
    document_id: str,
    body: ExplainIn,
    session: SessionDep,
    user: UserDep,
    storage: StorageDep,
    gateway: GatewayDep,
) -> StudyResult:
    gateway = _require_ai(gateway)
    document = _get_document(session, document_id, user)
    ir = _load_ir(document, storage)

    if body.node_id is None:
        req = ExplainRequest(
            level=body.level,
            document_title=ir.title,
            passage=document_text(ir, limit=60_000),
            context="",
            kind="summary",
        )
    else:
        node = next((n for n in ir.nodes if n.id == body.node_id), None)
        if node is None:
            raise _problem(422, "That passage is not part of this document.")
        text = node_text(node)
        if body.quote and body.quote.strip() not in text:
            raise _problem(422, "The selected text could not be found in that passage.")
        req = ExplainRequest(
            level=body.level,
            document_title=ir.title,
            passage=(body.quote or text).strip(),
            context=section_context(ir, node.id),
        )

    with _explain_unavailable():
        result = gateway.explain(document_id=document.id, node_id=body.node_id, req=req)
    if result is None:
        raise _problem(502, _UNAVAILABLE)
    return result


@router.post("/documents/{document_id}/ask", response_model=StudyResult)
def ask(
    document_id: str,
    body: AskIn,
    session: SessionDep,
    user: UserDep,
    storage: StorageDep,
    settings: SettingsDep,
    gateway: GatewayDep,
) -> StudyResult:
    gateway = _require_ai(gateway)
    document = _get_document(session, document_id, user)
    ir = _load_ir(document, storage)

    focus = body.quote
    if focus is None and body.node_id is not None:
        node = next((n for n in ir.nodes if n.id == body.node_id), None)
        focus = node_text(node) if node else None

    req = AskRequest(
        level=body.level,
        document_title=ir.title,
        document_text=document_text(ir),
        question=body.question.strip(),
        focus=focus,
        history=tuple(ChatTurn(role=t.role, text=t.text) for t in body.history),
        web_search=body.web_search and _web_search_allowed(settings),
    )
    with _explain_unavailable():
        result = gateway.ask(document_id=document.id, req=req)
    if result is None:
        raise _problem(502, _UNAVAILABLE)
    return result


def _web_search_allowed(settings: Settings) -> bool:
    return settings.ai_web_search


# --- Practice questions -----------------------------------------------------------------


class PracticeIn(BaseModel):
    node_id: str | None = Field(
        default=None, max_length=40, description="A section heading; omit for the whole paper."
    )
    level: ReadingLevel = "high_school"
    count: int = Field(default=5, ge=1, le=10)
    avoid: list[str] = Field(default_factory=list, max_length=60)


@router.post("/documents/{document_id}/practice", response_model=StudyResult)
def practice(
    document_id: str,
    body: PracticeIn,
    session: SessionDep,
    user: UserDep,
    storage: StorageDep,
    gateway: GatewayDep,
) -> StudyResult:
    gateway = _require_ai(gateway)
    document = _get_document(session, document_id, user)
    ir = _load_ir(document, storage)
    passages = study_passages(ir, body.node_id)
    if not passages:
        raise _problem(422, "There is no text in that part of the document to practise on.")
    req = PracticeRequest(
        level=body.level,
        document_title=ir.title,
        passages=tuple(passages),
        count=body.count,
        avoid=tuple(q[:300] for q in body.avoid),
    )
    with _explain_unavailable():
        result = gateway.practice(document_id=document.id, node_id=body.node_id, req=req)
    if result is None:
        raise _problem(502, _UNAVAILABLE)
    # Keep only questions tied to a real passage, so every answer can be checked.
    known = {pid for pid, _ in passages}
    questions = [q for q in result.output.get("questions", []) if q.get("passage_id") in known]
    if not questions:
        raise _problem(502, _UNAVAILABLE)
    return result.model_copy(update={"output": {"questions": questions}})


# --- Finding a figure from a description -------------------------------------------------

MAX_SEARCH_DOCUMENTS = 12
MAX_SEARCH_FIGURES = 300


class FindFiguresIn(BaseModel):
    query: str = Field(min_length=2, max_length=500)


class FigureFound(BaseModel):
    document_id: str
    figure_id: str
    why: str


class FindFiguresOut(BaseModel):
    matches: list[FigureFound]
    model: str


def _figure_text(ir: SemanticDocument, fig: Figure) -> str:
    parts = [f"Document: {ir.title}"]
    if fig.number:
        parts.append(f"Figure {fig.number}")
    if fig.caption:
        parts.append(f"Caption: {fig.caption}")
    if fig.title:
        parts.append(f"Title in the figure: {fig.title}")
    if fig.labels:
        parts.append("Words in the figure: " + " · ".join(fig.labels[:40]))
    if fig.description:
        parts.append(f"Description: {fig.description.text}")
    return "\n".join(parts)


@router.post("/figures/find", response_model=FindFiguresOut)
def find_figures(
    body: FindFiguresIn,
    session: SessionDep,
    user: UserDep,
    storage: StorageDep,
    gateway: GatewayDep,
) -> FindFiguresOut:
    """The figures that match what a reader remembers, from the documents the
    Visual explorer shows (their most recent ready ones)."""
    gateway = _require_ai(gateway)
    documents = session.scalars(
        select(Document)
        .where(Document.owner_id == user.id, Document.status == JobState.READY)
        .order_by(Document.created_at.desc())
        .limit(MAX_SEARCH_DOCUMENTS)
    ).all()
    figures: list[tuple[str, str]] = []
    for document in documents:
        if not storage.exists(semantic_key(document.id)):
            continue
        ir = SemanticDocument.model_validate_json(storage.get(semantic_key(document.id)))
        for node in ir.nodes:
            if isinstance(node, Figure) and node.region_detected:
                figures.append((f"{document.id}/{node.id}", _figure_text(ir, node)))
    figures = figures[:MAX_SEARCH_FIGURES]
    if not figures:
        return FindFiguresOut(matches=[], model="")

    req = FindFigureRequest(query=body.query.strip(), figures=tuple(figures))
    with _explain_unavailable():
        result = gateway.find_figures(document_id=documents[0].id, req=req)
    if result is None:
        raise _problem(502, _UNAVAILABLE)
    known = {key for key, _ in figures}
    matches = []
    for m in result.output.get("matches", []):
        if m.get("key") in known:
            document_id, figure_id = m["key"].split("/", 1)
            matches.append(FigureFound(document_id=document_id, figure_id=figure_id, why=m["why"]))
    return FindFiguresOut(matches=matches, model=result.model)
