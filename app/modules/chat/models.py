"""Chat: each user's own conversations, their messages, and the media files a message carries."""

from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime
from app.modules.identity import clock

DIRECTIONS = ("out", "in")
STATUSES = ("saved", "sending", "sent", "failed")
MAX_FILES = 10


def _now() -> datetime:
    return clock.now()


class Conversation(Base):
    __tablename__ = "chat_conversations"
    __table_args__ = (
        UniqueConstraint("owner_id", "title_key", name="uq_chat_conversations_owner_title"),
        Index("ix_chat_conversations_owner_last", "owner_id", "last_message_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    title: Mapped[str] = mapped_column(String(100))
    title_key: Mapped[str] = mapped_column(String(100))  # lower case, trimmed: unique per owner
    last_message_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    last_preview: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return f"Conversation(id={self.id!r}, owner_id={self.owner_id!r}, title={self.title!r})"


class Message(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        CheckConstraint("direction IN ('out', 'in')", name="direction"),
        CheckConstraint(
            "(direction = 'in' AND status IS NULL) OR "
            "(direction = 'out' AND status IN ('saved', 'sending', 'sent', 'failed'))",
            name="status",
        ),
        UniqueConstraint("conversation_id", "external_id", name="uq_chat_messages_external"),
        Index("ix_chat_messages_timeline", "conversation_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("chat_conversations.id", ondelete="CASCADE")
    )
    direction: Mapped[str] = mapped_column(String(3))
    body: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str | None] = mapped_column(String(10))  # outgoing only
    error: Mapped[str | None] = mapped_column(String(500))
    # a short line under an outgoing message while a send/receive module works on it (C2)
    delivery_note: Mapped[str | None] = mapped_column(String(200))
    external_id: Mapped[str | None] = mapped_column(String(200))  # set by the send/receive module
    sender_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    media_links: Mapped[list["MessageMedia"]] = relationship(
        order_by="MessageMedia.position",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"Message(id={self.id!r}, direction={self.direction!r}, status={self.status!r})"


class MessageMedia(Base):
    """A file a message carries, at its place (0-9) in the message."""

    __tablename__ = "chat_message_media"
    __table_args__ = (CheckConstraint("position BETWEEN 0 AND 9", name="position"),)

    message_id: Mapped[int] = mapped_column(
        ForeignKey("chat_messages.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    media_id: Mapped[int] = mapped_column(
        ForeignKey("media_items.id", ondelete="RESTRICT"), index=True
    )
