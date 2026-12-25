"""mcp: personal tokens Claude Code sends to /mcp (only their SHA-256 is kept)."""

from datetime import datetime

from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime
from app.modules.identity import clock

MAX_LABEL = 60


def _now() -> datetime:
    return clock.now()


class McpToken(Base):
    __tablename__ = "mcp_tokens"
    __table_args__ = (UniqueConstraint("user_id", "label_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(MAX_LABEL))
    label_key: Mapped[str] = mapped_column(String(MAX_LABEL))  # casefolded label, for uniqueness
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    prefix: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())

    def __repr__(self) -> str:
        return f"McpToken(id={self.id!r}, user_id={self.user_id!r}, prefix={self.prefix!r})"
