"""The muse.ai session of each Gmail: its exported cookies, their state, and a quota block."""

from datetime import datetime

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime
from app.modules.identity import clock

STATES = ("none", "live", "expired", "login_failed")
BLOCK_KINDS = ("week", "time")
MAX_STATE_MESSAGE = 500
MAX_BLOCK_MESSAGE = 600


def _now() -> datetime:
    return clock.now()


class MuseAccountRow(Base):
    """One row per Gmail that ever had a Muse login; a Gmail with no row counts as "none"."""

    __tablename__ = "muse_accounts"

    gmail_account_id: Mapped[int] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="CASCADE"), primary_key=True
    )
    cookies: Mapped[str] = mapped_column(Text, default="")  # encrypted JSON; empty when none
    cookies_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    state: Mapped[str] = mapped_column(String(12), default="none")
    state_message: Mapped[str] = mapped_column(String(MAX_STATE_MESSAGE), default="")
    blocked_until: Mapped[datetime | None] = mapped_column(UTCDateTime())
    block_kind: Mapped[str] = mapped_column(String(4), default="")
    block_message: Mapped[str] = mapped_column(String(MAX_BLOCK_MESSAGE), default="")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return f"MuseAccountRow(gmail_account_id={self.gmail_account_id!r}, state={self.state!r})"
