"""Gmail accounts kept in the pool (storage only, D7)."""

from datetime import datetime

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, UTCDateTime
from app.modules.identity import clock

STATUSES = ("new", "active", "verify", "disabled")
STATUS_LABELS = {
    "new": "Chưa dùng",
    "active": "Đang dùng",
    "verify": "Cần xác minh",
    "disabled": "Bị khóa",
}


def _now() -> datetime:
    return clock.now()


class GmailAccount(Base):
    __tablename__ = "gmail_accounts"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_encrypted: Mapped[str] = mapped_column(Text)
    recovery_email: Mapped[str] = mapped_column(String(254), default="")
    recovery_phone: Mapped[str] = mapped_column(String(32), default="")
    totp_secret_encrypted: Mapped[str] = mapped_column(Text, default="")
    backup_codes_encrypted: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(10), default="new")
    notes: Mapped[str] = mapped_column(String(1000), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    def __repr__(self) -> str:
        return f"GmailAccount(id={self.id!r}, email={self.email!r}, secrets=***)"

    @property
    def has_totp(self) -> bool:
        return bool(self.totp_secret_encrypted)

    @property
    def has_backup_codes(self) -> bool:
        return bool(self.backup_codes_encrypted)

    @property
    def status_label(self) -> str:
        return STATUS_LABELS[self.status]
