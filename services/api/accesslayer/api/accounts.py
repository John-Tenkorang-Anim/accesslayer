"""Accounts.

POST /auth/signup   create an account and sign in
POST /auth/login    sign in
POST /auth/logout   sign out (this browser)
GET  /auth/me       who is signed in (401 if nobody)

The sign-in is an HttpOnly cookie. The web app reaches the API through its own
address (/api/...), so the cookie belongs to the web app's site and is sent
with every request, figure and page image, without any script seeing it.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response
from pydantic import BaseModel, Field

from accesslayer import auth
from accesslayer.api.routes import SessionDep, SettingsDep, UserDep, _problem
from accesslayer.config import Settings
from accesslayer.db import User

router = APIRouter(prefix="/auth")


class Credentials(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=auth.MAX_PASSWORD)


class AccountView(BaseModel):
    email: str
    created_at: str

    @classmethod
    def of(cls, user: User) -> AccountView:
        return cls(email=user.email, created_at=user.created_at.isoformat())


def _secure(request: Request, settings: Settings) -> bool:
    if settings.cookie_secure is not None:
        return settings.cookie_secure
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    return scheme.split(",")[0].strip() == "https"


def _sign_in(response: Response, request: Request, settings: Settings, token: str) -> None:
    response.set_cookie(
        auth.COOKIE,
        token,
        max_age=settings.session_days * 24 * 3600,
        httponly=True,
        secure=_secure(request, settings),
        samesite="lax",
        path="/",
    )


@router.post("/signup", status_code=201, response_model=AccountView)
def signup(
    body: Credentials,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> AccountView:
    if not settings.allow_signup:
        raise _problem(403, "New accounts can't be created on this server. Ask its owner.")
    try:
        user = auth.create_user(session, body.email, body.password)
    except auth.AuthError as exc:
        raise _problem(exc.status, str(exc)) from exc
    _sign_in(response, request, settings, auth.start_session(session, user, settings.session_days))
    return AccountView.of(user)


@router.post("/login", response_model=AccountView)
def login(
    body: Credentials,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> AccountView:
    try:
        user = auth.authenticate(session, body.email, body.password)
    except auth.AuthError as exc:
        raise _problem(exc.status, str(exc)) from exc
    _sign_in(response, request, settings, auth.start_session(session, user, settings.session_days))
    return AccountView.of(user)


@router.post("/logout", status_code=204)
def logout(
    response: Response,
    session: SessionDep,
    token: Annotated[str | None, Cookie(alias=auth.COOKIE)] = None,
) -> Response:
    auth.end_session(session, token)
    response.status_code = 204
    response.delete_cookie(auth.COOKIE, path="/")
    return response


@router.get("/me", response_model=AccountView)
def me(user: UserDep) -> AccountView:
    return AccountView.of(user)
