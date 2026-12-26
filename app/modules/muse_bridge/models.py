"""muse-bridge: which Gmail a conversation sends to Muse with, and one row per send to tool-muse."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime
from app.modules.identity import clock

RATIOS = ("9:16", "16:9", "1:1")


class MuseKind(StrEnum):
    """What a Muse send makes (D36)."""

    VIDEO = "video"
    IMAGE = "image"


KINDS = tuple(kind.value for kind in MuseKind)
JOB_STATUSES = ("preparing", "queued", "running", "done", "failed")
ERROR_KINDS = ("", "logout", "quota_week", "quota_time", "other")
MAX_ERROR = 500


def _now() -> datetime:
    return clock.now()


class MuseConversation(Base):
    """The Muse settings of one chat conversation; no row = the conversation does not go to Muse."""

    __tablename__ = "muse_conversations"
    __table_args__ = (
        CheckConstraint("ratio IN ('9:16', '16:9', '1:1')", name="ratio"),
        CheckConstraint("kind IN ('video', 'image')", name="kind"),
    )

    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE"), primary_key=True
    )
    gmail_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="SET NULL")
    )
    ratio: Mapped[str] = mapped_column(String(5), default="9:16")
    kind: Mapped[str] = mapped_column(String(5), default=MuseKind.VIDEO, server_default="video")
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return (
            f"MuseConversation(conversation_id={self.conversation_id!r}, "
            f"gmail_account_id={self.gmail_account_id!r})"
        )


class MuseJob(Base):
    """One send (or resend) of an outgoing chat message to tool-muse."""

    __tablename__ = "muse_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('preparing', 'queued', 'running', 'done', 'failed')", name="status"
        ),
        CheckConstraint(
            "error_kind IN ('', 'logout', 'quota_week', 'quota_time', 'other')", name="error_kind"
        ),
        CheckConstraint("kind IN ('video', 'image')", name="kind"),
        Index("ix_muse_jobs_status", "status"),
        Index("ix_muse_jobs_message", "message_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # SET NULL: a conversation deleted while its video is made leaves the job, so the worker can
    # still cancel / clean it up on tool-muse, then delete the row (D28)
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="SET NULL")
    )
    gmail_account_id: Mapped[int | None] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="SET NULL")
    )
    runner_job_id: Mapped[str | None] = mapped_column(String(40))  # tool-muse's id once sent
    # copied from the conversation when sent: the result is fetched by the job's kind (D36)
    kind: Mapped[str] = mapped_column(String(5), default=MuseKind.VIDEO, server_default="video")
    status: Mapped[str] = mapped_column(String(10), default="preparing")
    error_kind: Mapped[str] = mapped_column(String(12), default="")
    error: Mapped[str] = mapped_column(String(MAX_ERROR), default="")
    thread_url: Mapped[str] = mapped_column(String(300), default="")
    result_media_id: Mapped[int | None] = mapped_column(  # the video or image once stored
        ForeignKey("media_items.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return f"MuseJob(id={self.id!r}, message_id={self.message_id!r}, status={self.status!r})"
