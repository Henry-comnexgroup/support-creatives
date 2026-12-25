"""MCP tokens: `scm_` + 32 random bytes, shown once; the database keeps only their SHA-256."""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.identity.service_roles import effective_permissions
from app.modules.mcp.models import MAX_LABEL, McpToken

PREFIX = "scm_"
MAX_TOKENS = 10
TOUCH_EVERY = timedelta(minutes=1)


class TokenError(ValueError):
    """The token cannot be created; the message says why."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True, slots=True)
class NewToken:
    token: str  # the only time the token exists in clear
    row: McpToken


def new_token() -> str:
    return PREFIX + secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def display_prefix(token: str) -> str:
    """What the account page shows to tell tokens apart: `scm_` and four characters."""
    return token[:8]


def clean_label(raw: str) -> str:
    label = " ".join(raw.split())
    if not label:
        raise TokenError("Hãy đặt nhãn cho token.")
    if len(label) > MAX_LABEL:
        raise TokenError(f"Nhãn tối đa {MAX_LABEL} ký tự.")
    return label


def create(db: Session, user_id: int, raw_label: str, *, days: int) -> NewToken:
    label = clean_label(raw_label)
    key = label.casefold()
    owned = list_for(db, user_id)
    if any(row.label_key == key for row in owned):
        raise TokenError("Bạn đã có token tên này.")
    if len(owned) >= MAX_TOKENS:
        raise TokenError(f"Mỗi người tối đa {MAX_TOKENS} token. Hãy thu hồi token không dùng nữa.")
    token = new_token()
    now = clock.now()
    row = McpToken(
        user_id=user_id,
        label=label,
        label_key=key,
        token_hash=hash_token(token),
        prefix=display_prefix(token),
        created_at=now,
        expires_at=now + timedelta(days=days),
    )
    db.add(row)
    db.commit()
    return NewToken(token, row)


def verify(db: Session, token: str) -> tuple[User, frozenset[str]] | None:
    """The token's user and permissions now; None if unknown, expired or the user is locked."""
    if not token.startswith(PREFIX):
        return None
    row = db.scalar(select(McpToken).where(McpToken.token_hash == hash_token(token)))
    now = clock.now()
    if row is None or row.expires_at <= now:
        return None
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        return None
    if row.last_used_at is None or now - row.last_used_at >= TOUCH_EVERY:
        row.last_used_at = now
        db.commit()
    return user, effective_permissions(user)


def list_for(db: Session, user_id: int) -> list[McpToken]:
    stmt = (
        select(McpToken)
        .where(McpToken.user_id == user_id)
        .order_by(McpToken.created_at.desc(), McpToken.id.desc())
    )
    return list(db.scalars(stmt))


def revoke(db: Session, user_id: int, token_id: int) -> bool:
    """Delete one of the user's own tokens; False when it is not theirs (or gone)."""
    result = db.execute(
        delete(McpToken).where(McpToken.id == token_id, McpToken.user_id == user_id)
    )
    db.commit()
    return bool(result.rowcount)


def revoke_all(db: Session, user_id: int) -> int:
    result = db.execute(delete(McpToken).where(McpToken.user_id == user_id))
    db.commit()
    return result.rowcount
