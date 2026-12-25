"""Login sessions: a random token in the cookie, only its SHA-256 in the database."""

import hashlib
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from fastapi import Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.identity import clock
from app.modules.identity.models import User, UserSession

COOKIE = "sc_session"
TOUCH_EVERY = timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class NewSession:
    token: str
    session: UserSession


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db: Session, user: User, *, days: int, ip: str, user_agent: str) -> NewSession:
    token = secrets.token_urlsafe(32)
    now = clock.now()
    session = UserSession(
        token_hash=hash_token(token),
        user_id=user.id,
        csrf_token=secrets.token_urlsafe(32),
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=days),
        ip=ip[:64],
        user_agent=user_agent[:200],
    )
    db.add(session)
    db.commit()
    return NewSession(token, session)


def load_session(db: Session, token: str | None) -> UserSession | None:
    """The live session for this token; expired sessions and locked users are dropped."""
    if not token:
        return None
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None:
        return None
    if session.expires_at <= clock.now() or not session.user.is_active:
        db.delete(session)
        db.commit()
        return None
    return session


def touch(db: Session, session: UserSession) -> None:
    now = clock.now()
    if now - session.last_seen_at >= TOUCH_EVERY:
        session.last_seen_at = now
        db.commit()


def revoke(db: Session, session: UserSession) -> None:
    db.delete(session)
    db.commit()


RevokeAllHook = Callable[[Session, int], object]
_revoke_all_hooks: list[RevokeAllHook] = []


def register_revoke_all_hook(hook: RevokeAllHook) -> None:
    """Run `hook(db, user_id)` whenever every session of a user ends (password reset, lock), so
    other credentials of that user (e.g. MCP tokens) end too. Registering twice is a no-op."""
    if hook not in _revoke_all_hooks:
        _revoke_all_hooks.append(hook)


def revoke_all(db: Session, user_id: int) -> int:
    result = db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    db.commit()
    for hook in list(_revoke_all_hooks):
        hook(db, user_id)
    return result.rowcount


def revoke_others(db: Session, current: UserSession) -> int:
    result = db.execute(
        delete(UserSession).where(
            UserSession.user_id == current.user_id, UserSession.id != current.id
        )
    )
    db.commit()
    return result.rowcount


def set_cookie(response: Response, token: str, *, days: int, secure: bool) -> None:
    response.set_cookie(
        COOKIE,
        token,
        max_age=days * 24 * 3600,
        path="/",
        httponly=True,
        samesite="lax",
        secure=secure,
    )


def clear_cookie(response: Response, *, secure: bool) -> None:
    response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax", secure=secure)
