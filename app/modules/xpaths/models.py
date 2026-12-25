"""XPaths the browser automation looks elements up with, and the history of their values."""

from datetime import datetime

from sqlalchemy import ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime
from app.modules.identity import clock


def _now() -> datetime:
    return clock.now()


class XPath(Base):
    __tablename__ = "xpaths"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True)
    value: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(String(500), default="")
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    revisions: Mapped[list["XPathRevision"]] = relationship(
        back_populates="xpath", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:
        return f"XPath(id={self.id!r}, code={self.code!r})"

    @property
    def group(self) -> str:
        """The first part of the code: gmail.login.email_input belongs to `gmail`."""
        return self.code.partition(".")[0]


class XPathRevision(Base):
    __tablename__ = "xpath_revisions"
    __table_args__ = (Index("ix_xpath_revisions_xpath_id_id", "xpath_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    xpath_id: Mapped[int] = mapped_column(ForeignKey("xpaths.id", ondelete="CASCADE"))
    value: Mapped[str] = mapped_column(Text)
    changed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    changed_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    xpath: Mapped[XPath] = relationship(back_populates="revisions")


class XPathCode(Base):
    """Every code ever issued. Deleting an XPath keeps its row, so a code is never given twice."""

    __tablename__ = "xpath_codes"

    code: Mapped[str] = mapped_column(String(100), primary_key=True)
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
