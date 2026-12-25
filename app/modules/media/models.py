"""The media store (kho media): one row per distinct image or video; files live on the volume.

Users name their own types (D30) and rename files (D31); `original_name` keeps the upload's name.
"""

from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime
from app.modules.identity import clock

KINDS = ("image", "video")
THUMB_STATUSES = ("pending", "ready", "unsupported")
THUMB_FORMATS = ("webp", "jpeg")
SOURCES = ("upload", "paste", "incoming", "demo")


def _now() -> datetime:
    return clock.now()


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class MediaType(Base):
    """A type users give files to find them again (D30), shared by the whole store."""

    __tablename__ = "media_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50))
    name_key: Mapped[str] = mapped_column(String(50), unique=True)  # naming.type_key(name)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return f"MediaType(id={self.id!r}, name={self.name!r})"


class MediaItem(Base):
    __tablename__ = "media_items"
    __table_args__ = (
        CheckConstraint(_one_of("kind", KINDS), name="kind"),
        CheckConstraint(_one_of("thumb_status", THUMB_STATUSES), name="thumb_status"),
        CheckConstraint(
            f"thumb_format IS NULL OR {_one_of('thumb_format', THUMB_FORMATS)}",
            name="thumb_format",
        ),
        CheckConstraint(_one_of("source", SOURCES), name="source"),
        CheckConstraint("size_bytes >= 0", name="size_bytes"),
        Index("ix_media_items_kind_created_at", "kind", "created_at"),
        Index("ix_media_items_type_id_created_at", "type_id", "created_at"),
        Index("ix_media_items_source_created_at", "source", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(10))
    format: Mapped[str] = mapped_column(String(10))
    mime: Mapped[str] = mapped_column(String(50))
    original_name: Mapped[str] = mapped_column(String(255))  # as uploaded, never changes
    name: Mapped[str] = mapped_column(String(255))  # shown and downloaded; users rename it (D31)
    name_key: Mapped[str] = mapped_column(String(255))  # search_key(name)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    # set by the browser together with the thumbnail; for display only
    width: Mapped[int | None] = mapped_column()
    height: Mapped[int | None] = mapped_column()
    duration_ms: Mapped[int | None] = mapped_column()
    thumb_status: Mapped[str] = mapped_column(String(12), default="pending")
    thumb_format: Mapped[str | None] = mapped_column(String(4))
    source: Mapped[str] = mapped_column(String(10))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, index=True)
    type_id: Mapped[int | None] = mapped_column(ForeignKey("media_types.id", ondelete="SET NULL"))
    type: Mapped[MediaType | None] = relationship(lazy="selectin")

    def __repr__(self) -> str:
        return f"MediaItem(id={self.id!r}, format={self.format!r}, name={self.name!r})"
