"""Browser profiles: a fixed fingerprint, a data folder, one proxy at most, any Gmail accounts."""

from datetime import datetime

from sqlalchemy import ForeignKey, LargeBinary, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime
from app.modules.identity import clock

OSES = ("windows", "macos", "linux")
# the app runs on Linux: a fake Windows/macOS fingerprint would not match the machine
DEFAULT_OS = "linux"
OS_LABELS = {"windows": "Windows", "macos": "macOS", "linux": "Linux"}


def _now() -> datetime:
    return clock.now()


class Profile(Base):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    name_key: Mapped[str] = mapped_column(String(100), unique=True)  # lower case, trimmed
    notes: Mapped[str] = mapped_column(String(500), default="")
    os: Mapped[str] = mapped_column(String(10))
    fingerprint: Mapped[bytes] = mapped_column(LargeBinary)  # zlib-packed JSON
    # read from the fingerprint when it is made, so the list needs no unpacking
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    screen_width: Mapped[int | None] = mapped_column()
    screen_height: Mapped[int | None] = mapped_column()
    cpu_cores: Mapped[int | None] = mapped_column()
    gpu_renderer: Mapped[str] = mapped_column(String(300), default="")
    fingerprint_created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    data_key: Mapped[str] = mapped_column(String(32), unique=True)  # the data folder's name
    proxy_id: Mapped[int | None] = mapped_column(
        ForeignKey("proxies.id", ondelete="RESTRICT"), index=True
    )
    last_opened_at: Mapped[datetime | None] = mapped_column(UTCDateTime())
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)
    gmail_links: Mapped[list["ProfileGmailAccount"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"Profile(id={self.id!r}, name={self.name!r}, os={self.os!r})"

    @property
    def os_label(self) -> str:
        return OS_LABELS.get(self.os, self.os)


class ProfileGmailAccount(Base):
    """A Gmail account given to a profile; an account belongs to at most one profile."""

    __tablename__ = "profile_gmail_accounts"

    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    gmail_account_id: Mapped[int] = mapped_column(
        ForeignKey("gmail_accounts.id", ondelete="RESTRICT"), primary_key=True, unique=True
    )
    profile: Mapped[Profile] = relationship(back_populates="gmail_links")
