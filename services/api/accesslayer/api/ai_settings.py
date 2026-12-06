"""Connecting an AI model from the app.

    GET    /settings/ai     what is connected (never the key itself)
    POST   /settings/ai     check a key with Anthropic, then save it
    DELETE /settings/ai     forget the saved key

Only the person running AccessLayer should change this. Without an admin token
configured, changes are accepted only from the computer the API runs on
(and not through a proxy). With ``ACCESSLAYER_ADMIN_TOKEN`` set, a request
must carry it in the ``X-AccessLayer-Admin`` header instead.
"""

from __future__ import annotations

import hmac
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from accesslayer.ai import connection
from accesslayer.api.routes import SettingsDep, _problem
from accesslayer.config import Settings

router = APIRouter()

_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


class AIConnectionView(BaseModel):
    connected: bool
    source: Literal["app", "environment"] | None
    provider: str | None
    model: str | None
    model_label: str | None
    key_hint: str | None
    models: dict[str, str]
    can_change: bool
    needs_admin_token: bool


class ConnectIn(BaseModel):
    api_key: str = Field(min_length=20, max_length=400)
    model: str = "claude-opus-5-5"


def _view(request: Request, settings: Settings) -> AIConnectionView:
    conn = connection.current(settings)
    return AIConnectionView(
        connected=conn is not None,
        source=conn.source if conn else None,
        provider="Anthropic" if conn else None,
        model=conn.model if conn else None,
        model_label=connection.MODELS.get(conn.model, conn.model) if conn else None,
        key_hint=conn.key_hint if conn else None,
        models=connection.MODELS,
        can_change=_may_change(request, settings),
        needs_admin_token=bool(settings.admin_token),
    )


def _may_change(request: Request, settings: Settings) -> bool:
    if settings.admin_token:
        given = request.headers.get("x-accesslayer-admin", "")
        return hmac.compare_digest(given.encode(), settings.admin_token.encode())
    host = request.client.host if request.client else ""
    forwarded = "x-forwarded-for" in request.headers or "forwarded" in request.headers
    return host in _LOCAL_HOSTS and not forwarded


def _require_change(request: Request, settings: Settings) -> None:
    if _may_change(request, settings):
        return
    if settings.admin_token:
        raise _problem(403, "The admin token is missing or wrong.")
    raise _problem(
        403,
        "The AI connection can only be changed on the computer running AccessLayer, or with "
        "an admin token (ACCESSLAYER_ADMIN_TOKEN).",
    )


def check_key(api_key: str, model: str) -> str | None:
    """Ask Anthropic whether this key can use this model. Costs nothing.

    Returns a sentence to show if it can't; None if it can.
    """
    import anthropic

    client = anthropic.Anthropic(api_key=api_key, max_retries=1, timeout=20.0)
    try:
        client.models.retrieve(model)
    except anthropic.AuthenticationError:
        return "Anthropic did not accept this key. Check that it was copied in full."
    except (anthropic.PermissionDeniedError, anthropic.NotFoundError):
        return "This key can't use that model. Choose another model, or check the key's workspace."
    except anthropic.APIConnectionError:
        return "AccessLayer couldn't reach Anthropic to check the key. Check the connection."
    except anthropic.APIStatusError as exc:
        return f"Anthropic couldn't check the key just now (error {exc.status_code}). Try again."
    return None


@router.get("/settings/ai", response_model=AIConnectionView)
def get_ai_connection(request: Request, settings: SettingsDep) -> AIConnectionView:
    return _view(request, settings)


@router.post("/settings/ai", response_model=AIConnectionView)
def connect_ai(body: ConnectIn, request: Request, settings: SettingsDep) -> AIConnectionView:
    _require_change(request, settings)
    if body.model not in connection.MODELS:
        raise _problem(422, "Choose one of the models offered.")
    api_key = body.api_key.strip()
    if any(ch.isspace() for ch in api_key):
        raise _problem(422, "The key should not contain spaces. Paste it again.")
    problem = check_key(api_key, body.model)
    if problem:
        raise _problem(422, problem)
    connection.save(settings, api_key=api_key, model=body.model)
    return _view(request, settings)


@router.delete("/settings/ai", response_model=AIConnectionView)
def disconnect_ai(request: Request, settings: SettingsDep) -> AIConnectionView:
    _require_change(request, settings)
    connection.forget(settings)
    return _view(request, settings)
