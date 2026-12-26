"""XPaths: create, edit, history, delete, and the lookups other modules call by code."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.identity import clock, service_users
from app.modules.identity.models import User
from app.modules.xpaths.models import XPath, XPathRevision
from app.modules.xpaths.validation import (
    XPathCodeError,
    XPathValueError,
    validate_code,
    validate_value,
)
from app.pagination import Page, paginate
from app.text import search_key

MAX_DESCRIPTION = 500
HISTORY_LIMIT = 50
UNKNOWN_USER = "—"


class XPathFormError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


class XPathNotFound(LookupError):  # noqa: N818 - the name the spec gives the contract
    """get_xpath/get_xpaths: these codes do not exist. Never answered with an empty string."""

    def __init__(self, codes: list[str]) -> None:
        super().__init__(
            f"Không có XPath nào mã: {', '.join(codes)}. Thêm ở trang XPath rồi chạy lại."
        )
        self.codes = codes


class RevisionNotFound(LookupError):  # noqa: N818 - reads like XPathNotFound
    """The revision does not exist, or belongs to another XPath."""


@dataclass(slots=True)
class XPathForm:
    code: str = ""  # read when creating only: a code never changes afterwards
    value: str = ""
    description: str = ""


@dataclass(frozen=True, slots=True)
class RevisionRow:
    id: int
    value: str
    changed_at: datetime
    changed_by: str
    current: bool


# ---------- what the code calls ----------


def get_xpath(db: Session, code: str) -> str:
    value = db.scalar(select(XPath.value).where(XPath.code == code))
    if value is None:
        raise XPathNotFound([code])
    return value


def get_xpaths(db: Session, codes: Iterable[str]) -> dict[str, str]:
    wanted = list(dict.fromkeys(codes))
    rows = db.execute(select(XPath.code, XPath.value).where(XPath.code.in_(wanted)))
    found = {code: value for code, value in rows}
    missing = [code for code in wanted if code not in found]
    if missing:
        raise XPathNotFound(missing)
    return {code: found[code] for code in wanted}


# ---------- create / edit / delete ----------


def find_xpath(db: Session, xpath_id: int) -> XPath | None:
    return db.get(XPath, xpath_id)


def _check_body(value: str, description: str, errors: dict[str, str]) -> tuple[str, str]:
    try:
        value = validate_value(value)
    except XPathValueError as error:
        errors["value"] = str(error)
    description = description.strip()
    if len(description) > MAX_DESCRIPTION:
        errors["description"] = f"Mô tả tối đa {MAX_DESCRIPTION} ký tự."
    return value, description


def create_xpath(db: Session, actor: User, form: XPathForm) -> XPath:
    errors: dict[str, str] = {}
    code = form.code.strip()
    try:
        code = validate_code(code)
        if db.scalar(select(XPath.id).where(XPath.code == code)) is not None:
            errors["code"] = "Mã định danh này đã có."
    except XPathCodeError as error:
        errors["code"] = str(error)
    value, description = _check_body(form.value, form.description, errors)
    if errors:
        raise XPathFormError(errors)

    xpath = XPath(code=code, value=value, description=description, updated_by_id=actor.id)
    xpath.revisions.append(XPathRevision(value=value, changed_by_id=actor.id))
    db.add(xpath)
    try:
        db.commit()
    except IntegrityError:  # two admins adding the same code at once
        db.rollback()
        raise XPathFormError({"code": "Mã định danh này đã có."}) from None
    return xpath


def update_xpath(db: Session, actor: User, xpath: XPath, form: XPathForm) -> bool:
    """Save value and description (never the code). True if anything changed."""
    errors: dict[str, str] = {}
    value, description = _check_body(form.value, form.description, errors)
    if errors:
        raise XPathFormError(errors)
    value_changed = value != xpath.value
    if not value_changed and description == xpath.description:
        return False
    if value_changed:
        db.add(XPathRevision(xpath_id=xpath.id, value=value, changed_by_id=actor.id))
        xpath.value = value
    xpath.description = description
    xpath.updated_at = clock.now()
    xpath.updated_by_id = actor.id
    db.commit()
    return True


def delete_xpath(db: Session, xpath: XPath) -> None:
    db.delete(xpath)
    db.commit()


# ---------- history ----------


def list_revisions(db: Session, xpath: XPath, limit: int = HISTORY_LIMIT) -> list[RevisionRow]:
    """The newest values first; the first one is the value in use."""
    stmt = (
        select(XPathRevision)
        .where(XPathRevision.xpath_id == xpath.id)
        .order_by(XPathRevision.id.desc())
        .limit(limit)
    )
    revisions = list(db.scalars(stmt))
    names = service_users.display_names(
        db, [r.changed_by_id for r in revisions if r.changed_by_id is not None]
    )
    return [
        RevisionRow(
            r.id, r.value, r.changed_at, names.get(r.changed_by_id or 0, UNKNOWN_USER), index == 0
        )
        for index, r in enumerate(revisions)
    ]


def revert_xpath(db: Session, actor: User, xpath: XPath, revision_id: int) -> bool:
    """Make an old value the current one again (a new revision; none is removed)."""
    revision = db.get(XPathRevision, revision_id)
    if revision is None or revision.xpath_id != xpath.id:
        raise RevisionNotFound(revision_id)
    return update_xpath(db, actor, xpath, XPathForm(xpath.code, revision.value, xpath.description))


# ---------- listing ----------


@dataclass(frozen=True, slots=True)
class XPathFilter:
    q: str = ""
    group: str = ""

    def params(self) -> dict[str, str]:
        return {"q": self.q, "group": self.group}


def _filtered(filters: XPathFilter) -> Select[tuple[XPath]]:
    stmt = select(XPath)
    if key := search_key(filters.q.strip()):
        stmt = stmt.where(
            or_(
                func.sc_search_key(XPath.code).contains(key, autoescape=True),
                func.sc_search_key(XPath.description).contains(key, autoescape=True),
                func.sc_search_key(XPath.value).contains(key, autoescape=True),
            )
        )
    if filters.group:
        stmt = stmt.where(XPath.code.startswith(f"{filters.group}.", autoescape=True))
    return stmt


def list_xpaths(db: Session, filters: XPathFilter, page: int = 1) -> Page:
    return paginate(db, _filtered(filters).order_by(XPath.code), page)


def groups(db: Session) -> list[str]:
    """The first part of every code in use, for the group filter."""
    first_part = func.substr(XPath.code, 1, func.instr(XPath.code, ".") - 1)
    return sorted(db.scalars(select(first_part).distinct()))


def updater_names(db: Session, xpaths: Sequence[XPath]) -> dict[int, str]:
    return service_users.display_names(db, [x.updated_by_id for x in xpaths if x.updated_by_id])
