"""Accounts: passwords, sign-in sessions, and who may open a document.

Passwords are hashed with scrypt (standard library, memory-hard). A sign-in
is a random token in an HttpOnly cookie; the database keeps only its SHA-256,
so a copy of the database cannot be used to sign in. Every document belongs to
the account that uploaded it, and anyone else is told it does not exist.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets
import threading
import time
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from accesslayer.db import AuthSession, Document, User, new_id, utcnow

COOKIE = "accesslayer_session"
MIN_PASSWORD = 10
MAX_PASSWORD = 1024
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SCRYPT = {"n": 2**14, "r": 8, "p": 1}


class AuthError(Exception):
    """A sentence to show the person as-is."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


# --- Passwords -------------------------------------------------------------------------


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, dklen=32, **_SCRYPT)
    parts = ["scrypt", str(_SCRYPT["n"]), str(_SCRYPT["r"]), str(_SCRYPT["p"])]
    parts += [base64.b64encode(salt).decode(), base64.b64encode(digest).decode()]
    return "$".join(parts)


def check_password(password: str, stored: str) -> bool:
    try:
        kind, n, r, p, salt, digest = stored.split("$")
        if kind != "scrypt":
            return False
        expected = base64.b64decode(digest)
        given = hashlib.scrypt(
            password.encode(),
            salt=base64.b64decode(salt),
            dklen=len(expected),
            n=int(n),
            r=int(r),
            p=int(p),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(given, expected)


# A hash to check against when the email is unknown, so a wrong email takes as
# long as a wrong password and does not reveal which emails have accounts.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


# --- Accounts ---------------------------------------------------------------------------


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if not _EMAIL.match(email) or len(email) > 320:
        raise AuthError("Enter an email address like name@example.org.", 422)
    return email


def check_new_password(password: str) -> None:
    if len(password) < MIN_PASSWORD:
        raise AuthError(f"Use a password of at least {MIN_PASSWORD} characters.", 422)
    if len(password) > MAX_PASSWORD:
        raise AuthError("That password is too long.", 422)


def create_user(session: Session, email: str, password: str) -> User:
    email = normalize_email(email)
    check_new_password(password)
    if session.scalar(select(User).where(User.email == email)) is not None:
        raise AuthError("There is already an account with this email. Sign in instead.", 409)
    first = session.scalar(select(User.id).limit(1)) is None
    user = User(id=new_id("usr"), email=email, password_hash=hash_password(password))
    session.add(user)
    session.flush()
    if first:
        # Documents uploaded before accounts existed belong to whoever set the server up.
        session.execute(
            update(Document).where(Document.owner_id.is_(None)).values(owner_id=user.id)
        )
    return user


def authenticate(session: Session, email: str, password: str) -> User:
    try:
        email = normalize_email(email)
    except AuthError:
        email = ""
    _throttle.check(email)
    user = session.scalar(select(User).where(User.email == email)) if email else None
    if not check_password(password, user.password_hash if user else _DUMMY_HASH) or user is None:
        _throttle.failed(email)
        raise AuthError("That email and password don't match an account.", 401)
    _throttle.clear(email)
    return user


# --- Sessions ---------------------------------------------------------------------------


def _token_id(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(session: Session, user: User, days: int) -> str:
    """Sign a browser in; returns the token for its cookie."""
    session.execute(delete(AuthSession).where(AuthSession.expires_at <= utcnow()))
    token = secrets.token_urlsafe(32)
    session.add(
        AuthSession(
            id=_token_id(token), user_id=user.id, expires_at=utcnow() + timedelta(days=days)
        )
    )
    return token


def user_for_token(session: Session, token: str | None) -> User | None:
    if not token or len(token) > 200:
        return None
    found = session.get(AuthSession, _token_id(token))
    if found is None:
        return None
    expires = found.expires_at
    if expires.tzinfo is None:  # SQLite returns naive datetimes
        expires = expires.replace(tzinfo=utcnow().tzinfo)
    if expires <= utcnow():
        session.delete(found)
        return None
    return session.get(User, found.user_id)


def end_session(session: Session, token: str | None) -> None:
    if token:
        found = session.get(AuthSession, _token_id(token))
        if found is not None:
            session.delete(found)


# --- Slowing down password guessing ------------------------------------------------------


class _Throttle:
    """After five wrong passwords for one email, wait a few minutes before the next try."""

    LIMIT = 5
    WINDOW = 15 * 60
    LOCK = 5 * 60

    def __init__(self) -> None:
        self._failures: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, email: str) -> None:
        with self._lock:
            now = time.monotonic()
            recent = [t for t in self._failures.get(email, []) if now - t < self.WINDOW]
            self._failures[email] = recent
            if len(recent) >= self.LIMIT and now - recent[-1] < self.LOCK:
                raise AuthError(
                    "Too many wrong passwords. Wait a few minutes, then try again.", 429
                )

    def failed(self, email: str) -> None:
        with self._lock:
            self._failures.setdefault(email, []).append(time.monotonic())

    def clear(self, email: str) -> None:
        with self._lock:
            self._failures.pop(email, None)


_throttle = _Throttle()
