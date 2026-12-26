"""Gmail accounts: create, edit, delete, import, reveal secrets; usage by other modules."""

import contextlib
import re
from collections.abc import Awaitable, Callable, Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.gmail_accounts import totp
from app.modules.gmail_accounts.cookie_text import CookieTextError
from app.modules.gmail_accounts.cookie_text import parse as parse_cookie
from app.modules.gmail_accounts.models import STATUSES, GmailAccount
from app.modules.gmail_accounts.parsing import MAX_CODE, MAX_PASSWORD, parse_many, valid_email
from app.modules.identity import clock
from app.modules.identity.models import User
from app.pagination import Page, paginate
from app.text import search_key

UsageCounter = Callable[[Session, int], int]
_usage_counters: list[UsageCounter] = []
MAX_PHONE = 32
MAX_BACKUP_CODES = 2000
MAX_NOTES = 1000
_PHONE = re.compile(r"^[0-9+().\s-]*$")


class GmailFormError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


class GmailActionError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(slots=True)
class GmailForm:
    email: str = ""
    password: str = ""  # never pre-filled; blank on edit keeps the stored one
    recovery_email: str = ""
    recovery_phone: str = ""
    totp_secret: str = ""  # never pre-filled; blank on edit keeps the stored one
    backup_codes: str = ""  # never pre-filled; blank on edit keeps the stored ones
    status: str = "new"
    notes: str = ""
    clear_totp: bool = False
    clear_backup_codes: bool = False
    extra_code: str = ""  # D38; never pre-filled; blank on edit keeps the stored one
    cookie: str = ""  # D38; never pre-filled; blank on edit keeps the stored one
    clear_extra_code: bool = False
    clear_cookie: bool = False

    @classmethod
    def of(cls, account: GmailAccount) -> "GmailForm":
        return cls(
            email=account.email,
            recovery_email=account.recovery_email,
            recovery_phone=account.recovery_phone,
            status=account.status,
            notes=account.notes,
        )


@dataclass(frozen=True, slots=True)
class GmailSecrets:
    password: str = field(repr=False)
    totp_secret: str = field(repr=False)
    backup_codes: str = field(repr=False)
    extra_code: str = field(default="", repr=False)  # D38
    cookie: str = field(default="", repr=False)  # D38: as pasted


@dataclass(slots=True)
class ImportResult:
    added: int = 0
    duplicates: int = 0
    updated: int = 0  # D38: stored accounts that got the code or cookie of their line
    added_with_cookie: int = 0  # D38
    errors: list[tuple[int, str, str]] = field(default_factory=list)
    added_ids: list[int] = field(default_factory=list)  # the new accounts, in line order
    notes: list[str] = field(default_factory=list)  # what extensions did with them (D34)
    # (template, its extension's prepared value): extensions' parts of the result panel (D35)
    sections: list[tuple[str, Any]] = field(default_factory=list)


# ---------- usage by other modules ----------


def register_usage_counter(counter: UsageCounter) -> Callable[[], None]:
    """profiles registers how many profiles hold an account; returns a function that unregisters."""
    _usage_counters.append(counter)
    return lambda: _usage_counters.remove(counter)


def usage_count(db: Session, account_id: int) -> int:
    return sum(counter(db, account_id) for counter in _usage_counters)


# ---------- what other modules add to the pages (D34) ----------


@dataclass(frozen=True, slots=True)
class RowInfo:
    """What an extension shows for one account: `data` goes to its cell template as `info`."""

    data: Any = None
    # what the row's delete confirmation says instead of the default (needs manage permission)
    delete_confirm: str | None = None


@dataclass(frozen=True, slots=True)
class DeletePlan:
    """An extension's say before an account is deleted.

    allow: nothing of its own goes; refuse: keep the account (`reason` is shown); also: `run`
    removes what it keeps for the account (e.g. its own profile) just before the account goes.
    """

    kind: str  # "allow" | "refuse" | "also"
    reason: str = ""
    label: str = ""  # what also goes, for one account: 'profile “a@gmail.com”'
    noun: str = ""  # what also goes, counted in a bulk delete: "profile riêng"
    run: Callable[[Session], Any] | None = None

    @classmethod
    def allow(cls) -> "DeletePlan":
        return cls("allow")

    @classmethod
    def refuse(cls, reason: str) -> "DeletePlan":
        return cls("refuse", reason=reason)

    @classmethod
    def also(cls, label: str, noun: str, run: Callable[[Session], Any]) -> "DeletePlan":
        return cls("also", label=label, noun=noun, run=run)


@dataclass(frozen=True, slots=True)
class ExtContext:
    """Who asks, for an extension's hooks: `state` is app.state (sessionmaker, settings...)."""

    state: Any
    actor: User
    permissions: frozenset[str]


class ExtFormError(Exception):
    """An extension's form part is wrong: field name -> message shown under it."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


@dataclass(frozen=True, slots=True)
class ExtNote:
    """One part of the toast after adding an account; a warning turns the toast to "info"."""

    text: str
    warning: bool = False


@dataclass(frozen=True, slots=True)
class CreatedAccount:
    id: int
    email: str


@dataclass(slots=True)
class ImportPart:
    """What an extension did with the new accounts of a paste: lines for the result panel, and
    `info` for its `import_result_template` (None shows no part)."""

    notes: list[str] = field(default_factory=list)
    info: Any = None


FormValues = Mapping[str, Any]
Prepare = Callable[[ExtContext, FormValues], Awaitable[Any]]
AfterCreate = Callable[[ExtContext, CreatedAccount, Any], Awaitable[list[ExtNote]]]
AfterImport = Callable[[ExtContext, list[int], FormValues], ImportPart]
BeforeDelete = Callable[[ExtContext, Session, GmailAccount], DeletePlan]


@dataclass(frozen=True, slots=True)
class AccountExtension:
    """What another module adds to the Gmail pages (profiles: its column and buttons).

    gmail-accounts never imports the module behind it. Templates get the account as `a` and the
    `RowInfo` from `rows` as `info` (None for accounts `rows` left out).
    """

    view_permission: str  # sees the column
    manage_permission: str  # gets the buttons
    header: str = ""
    cell_template: str = ""
    bulk_template: str = ""  # added to the bulk bar
    rows: Callable[[Session, list[int]], dict[int, RowInfo]] | None = None  # once per page
    # a "Có / Chưa có" filter: ?<filter_param>=has|none, from the accounts it holds
    filter_param: str = ""
    filter_label: str = ""
    held_ids: Callable[[Session], frozenset[int]] | None = None
    # the add panel: its own fields (template gets `ext_values`, `ext_errors`), checked by
    # `prepare` before the account is saved (raise ExtFormError), then `after_create`
    form_template: str = ""
    prepare: Prepare | None = None
    after_create: AfterCreate | None = None
    # the import panel: one option (template gets `ext_values`), then `after_import` with the
    # new accounts' ids (runs in the threadpool). Its ImportPart gives lines for the result
    # panel and, D35, the `info` its `import_result_template` is rendered with.
    import_template: str = ""
    after_import: AfterImport | None = None
    import_result_template: str = ""
    # deleting (holders of its manage permission): its plan for each account, and a sentence
    # added to the bulk delete confirmation
    before_delete: BeforeDelete | None = None
    bulk_delete_note: str = ""


_extensions: list[AccountExtension] = []


def register_extension(extension: AccountExtension) -> Callable[[], None]:
    """Returns a function that unregisters it (harmless to call twice)."""
    _extensions.append(extension)

    def unregister() -> None:
        with contextlib.suppress(ValueError):
            _extensions.remove(extension)

    return unregister


def extensions() -> list[AccountExtension]:
    return list(_extensions)


# ---------- secrets ----------


def reveal(cipher: Cipher, account: GmailAccount) -> GmailSecrets:
    def plain(token: str) -> str:
        return cipher.decrypt(token) if token else ""

    return GmailSecrets(
        plain(account.password_encrypted),
        plain(account.totp_secret_encrypted),
        plain(account.backup_codes_encrypted),
        plain(account.extra_code_encrypted),
        plain(account.cookies_encrypted),
    )


def cookie_texts(cipher: Cipher, accounts: Iterable[GmailAccount]) -> dict[int, str]:
    """D38: the stored Muse cookie of each account that has one, as pasted, by id. For the list's
    copy buttons, so only for people with gmail.reveal; one that cannot be decrypted is left out."""
    texts: dict[int, str] = {}
    for account in accounts:
        if not account.has_cookie:
            continue
        with contextlib.suppress(Exception):  # a changed key or damaged data
            texts[account.id] = cipher.decrypt(account.cookies_encrypted)
    return texts


def untried_cookies(cipher: Cipher, account: GmailAccount) -> list[dict[str, Any]]:
    """D38, for muse-login: the pasted Muse cookie read into Playwright cookies, while it has not
    been tried yet; [] when there is none, it was tried, or it cannot be read (never raises)."""
    if not account.has_cookie or account.cookie_state != "untried":
        return []
    try:
        return parse_cookie(cipher.decrypt(account.cookies_encrypted))
    except Exception:  # a changed key or damaged data: the password steps still work
        return []


def record_cookie_try(db: Session, account_id: int, worked: bool) -> None:
    """D38, for muse-login: how the pasted cookie's one try went ("used" or "dead"), and when."""
    account = db.get(GmailAccount, account_id)
    if account is None:  # deleted meanwhile
        return
    account.cookie_state = "used" if worked else "dead"
    account.cookie_tried_at = clock.now()
    db.commit()


def cookie_count(cipher: Cipher, account: GmailAccount) -> int:
    """How many cookies the stored Muse cookie holds; 0 when there is none or it cannot be read."""
    if not account.has_cookie:
        return 0
    try:
        return len(parse_cookie(cipher.decrypt(account.cookies_encrypted)))
    except Exception:  # a changed key or damaged data: the panel just shows no count
        return 0


def current_code(cipher: Cipher, account: GmailAccount) -> totp.TotpCode | None:
    """The 2FA code valid right now, or None when the account has no 2FA key."""
    if not account.has_totp:
        return None
    return totp.current(cipher.decrypt(account.totp_secret_encrypted))


# ---------- create / edit / delete ----------


def get_accounts(db: Session, account_ids: Iterable[int]) -> dict[int, GmailAccount]:
    """The accounts that exist among these ids, by id."""
    wanted = list(set(account_ids))
    stmt = select(GmailAccount).where(GmailAccount.id.in_(wanted))
    return {account.id: account for account in db.scalars(stmt)}


def get_account(db: Session, account_id: int) -> GmailAccount | None:
    return db.get(GmailAccount, account_id)


def _taken(db: Session, email: str, exclude: int | None) -> bool:
    stmt = select(GmailAccount.id).where(GmailAccount.email == email)
    if exclude is not None:
        stmt = stmt.where(GmailAccount.id != exclude)
    return db.scalar(stmt) is not None


def _clean(
    db: Session, cipher: Cipher, form: GmailForm, account: GmailAccount | None
) -> dict[str, object]:
    errors: dict[str, str] = {}
    values: dict[str, object] = {}

    email = form.email.strip().lower()
    if not valid_email(email):
        errors["email"] = "Email không hợp lệ."
    elif _taken(db, email, account.id if account else None):
        errors["email"] = "Email này đã có trong danh sách."
    values["email"] = email

    if len(form.password) > MAX_PASSWORD:
        errors["password"] = f"Mật khẩu tối đa {MAX_PASSWORD} ký tự."
    elif form.password:
        values["password_encrypted"] = cipher.encrypt(form.password)
    elif account is None:
        errors["password"] = "Nhập mật khẩu."  # noqa: S105 - message

    recovery_email = form.recovery_email.strip().lower()
    if recovery_email and not valid_email(recovery_email):
        errors["recovery_email"] = "Email khôi phục không hợp lệ."
    values["recovery_email"] = recovery_email

    phone = form.recovery_phone.strip()
    if not _PHONE.match(phone):
        errors["recovery_phone"] = "Số điện thoại chỉ gồm số, dấu cách và + - ( ) ."
    elif len(phone) > MAX_PHONE:
        errors["recovery_phone"] = f"Số điện thoại tối đa {MAX_PHONE} ký tự."
    values["recovery_phone"] = phone

    typed_key = form.totp_secret.strip()
    if typed_key:
        try:
            values["totp_secret_encrypted"] = cipher.encrypt(totp.normalize(typed_key))
        except totp.TotpSecretError as error:
            errors["totp_secret"] = str(error)
    elif form.clear_totp:
        values["totp_secret_encrypted"] = ""

    codes = form.backup_codes.strip()
    if len(codes) > MAX_BACKUP_CODES:
        errors["backup_codes"] = "Mã dự phòng tối đa 2.000 ký tự."
    elif codes:
        values["backup_codes_encrypted"] = cipher.encrypt(codes)
    elif form.clear_backup_codes:
        values["backup_codes_encrypted"] = ""

    code = form.extra_code.strip()
    if len(code) > MAX_CODE:
        errors["extra_code"] = f"Mã tối đa {MAX_CODE} ký tự."
    elif code:
        values["extra_code_encrypted"] = cipher.encrypt(code)
    elif form.clear_extra_code:
        values["extra_code_encrypted"] = ""

    cookie = form.cookie.strip()
    if cookie:
        try:
            parse_cookie(cookie)
        except CookieTextError as error:
            errors["cookie"] = str(error)
        else:  # a new cookie gets its own try at the next Muse login
            values["cookies_encrypted"] = cipher.encrypt(cookie)
            values["cookie_state"], values["cookie_tried_at"] = "untried", None
    elif form.clear_cookie:
        values["cookies_encrypted"] = ""
        values["cookie_state"], values["cookie_tried_at"] = "", None

    if form.status not in STATUSES:
        errors["status"] = "Trạng thái không hợp lệ."
    values["status"] = form.status

    notes = form.notes.strip()
    if len(notes) > MAX_NOTES:
        errors["notes"] = "Ghi chú tối đa 1.000 ký tự."
    values["notes"] = notes

    if errors:
        raise GmailFormError(errors)
    return values


def validate_new(db: Session, cipher: Cipher, form: GmailForm) -> None:
    """Raise GmailFormError as create_account would, without saving anything."""
    _clean(db, cipher, form, None)


def create_account(db: Session, cipher: Cipher, form: GmailForm) -> GmailAccount:
    account = GmailAccount(**_clean(db, cipher, form, None))
    db.add(account)
    db.commit()
    return account


def update_account(db: Session, cipher: Cipher, account: GmailAccount, form: GmailForm) -> None:
    for key, value in _clean(db, cipher, form, account).items():
        setattr(account, key, value)
    db.commit()


def delete_account(db: Session, account: GmailAccount) -> None:
    used = usage_count(db, account.id)
    if used:
        raise GmailActionError(
            f"Tài khoản {account.email} đang được {used} profile dùng. "
            "Gỡ khỏi profile trước khi xóa."
        )
    db.delete(account)
    db.commit()


def delete_many(db: Session, ids: list[int]) -> tuple[int, int]:
    """Delete the given accounts; ones held by a profile are skipped. Returns (deleted, skipped)."""
    deleted = skipped = 0
    for account in db.scalars(select(GmailAccount).where(GmailAccount.id.in_(ids))):
        if usage_count(db, account.id):
            skipped += 1
            continue
        db.delete(account)
        deleted += 1
    db.commit()
    return deleted, skipped


FLAGGABLE = ("new", "active")  # D37: only these turn "Cần xác minh" by themselves


def flag_verify(db: Session, account_id: int) -> bool:
    """D37: Meta holds this Gmail, so it turns "Cần xác minh" (`verify`) for a person to see to.

    Only from "Chưa dùng" or "Đang dùng": a Gmail a person set to "Bị khóa" stays so. True when the
    status changed.
    """
    account = db.get(GmailAccount, account_id)
    if account is None or account.status not in FLAGGABLE:
        return False
    account.status = "verify"
    db.commit()
    return True


def set_status_many(db: Session, ids: list[int], status: str) -> int:
    if status not in STATUSES:
        raise GmailActionError("Trạng thái không hợp lệ.")
    accounts = list(db.scalars(select(GmailAccount).where(GmailAccount.id.in_(ids))))
    for account in accounts:
        account.status = status
    db.commit()
    return len(accounts)


IMPORT_STATUS = "active"  # D35: a pasted list is meant to be used, so "Đang dùng" by default


def _stored(cipher: Cipher, token: str) -> str | None:
    """The plain text of a stored secret; None when there is none or it cannot be decrypted."""
    if not token:
        return None
    try:
        return cipher.decrypt(token)
    except Exception:  # a changed key or damaged data: whatever is pasted replaces it
        return None


def _attach(account: GmailAccount, cipher: Cipher, code: str, cookie: str) -> bool:
    """D38: the code and cookie of a pasted line; whether anything changed. An empty column, or
    the same text as stored, keeps what is stored, so pasting a list again never offers a cookie
    a second try. A new cookie starts untried: it gets its one try at the next Muse login."""
    changed = False
    if code and code != _stored(cipher, account.extra_code_encrypted):
        account.extra_code_encrypted = cipher.encrypt(code)
        changed = True
    if cookie and cookie != _stored(cipher, account.cookies_encrypted):
        account.cookies_encrypted = cipher.encrypt(cookie)
        account.cookie_state = "untried"
        account.cookie_tried_at = None
        changed = True
    return changed


def import_accounts(
    db: Session, cipher: Cipher, text: str, status: str = IMPORT_STATUS
) -> ImportResult:
    """Add every readable line with `status`; emails repeated in the paste are only counted.

    An email already stored keeps its password, status and profile. When its line has a code or a
    cookie other than the stored ones (D38) those are stored on it and it counts as updated;
    otherwise as a duplicate.

    Raises AccountLineError over the line limit, GmailActionError for an unknown status (before
    anything is added).
    """
    if status not in STATUSES:
        raise GmailActionError("Trạng thái không hợp lệ.")
    parsed = parse_many(text)
    result = ImportResult(errors=parsed.errors)
    wanted = {item.email for _number, item in parsed.items}
    known = {
        account.email: account
        for account in db.scalars(select(GmailAccount).where(GmailAccount.email.in_(wanted)))
    }
    seen: set[str] = set()
    added: list[GmailAccount] = []
    for _number, item in parsed.items:
        if item.email in seen:  # the first line of an email is the one used
            result.duplicates += 1
            continue
        seen.add(item.email)
        if (account := known.get(item.email)) is not None:
            if _attach(account, cipher, item.code, item.cookie):
                result.updated += 1
            else:
                result.duplicates += 1
            continue
        account = GmailAccount(
            email=item.email, password_encrypted=cipher.encrypt(item.password), status=status
        )
        _attach(account, cipher, item.code, item.cookie)
        db.add(account)
        added.append(account)
        result.added += 1
        result.added_with_cookie += bool(item.cookie)
    db.flush()
    result.added_ids = [account.id for account in added]
    db.commit()
    return result


# ---------- listing ----------


@dataclass(frozen=True, slots=True)
class GmailFilter:
    q: str = ""
    status: str = ""
    totp: str = ""  # "yes" has a 2FA key, "no" has none
    exclude_ids: frozenset[int] = frozenset()  # never part of the result (profiles: taken accounts)
    include_ids: frozenset[int] | None = None  # only these, when set (an extension's filter, D34)
    extra: tuple[tuple[str, str], ...] = ()  # extension filter values the pager must keep

    def params(self) -> dict[str, str]:
        return {"q": self.q, "status": self.status, "totp": self.totp, **dict(self.extra)}


def _filtered(filters: GmailFilter) -> Select[tuple[GmailAccount]]:
    stmt = select(GmailAccount)
    if key := search_key(filters.q.strip()):
        stmt = stmt.where(
            or_(
                func.sc_search_key(GmailAccount.email).contains(key, autoescape=True),
                func.sc_search_key(GmailAccount.recovery_email).contains(key, autoescape=True),
                func.sc_search_key(GmailAccount.notes).contains(key, autoescape=True),
            )
        )
    if filters.status in STATUSES:
        stmt = stmt.where(GmailAccount.status == filters.status)
    if filters.exclude_ids:
        stmt = stmt.where(GmailAccount.id.not_in(filters.exclude_ids))
    if filters.include_ids is not None:
        stmt = stmt.where(GmailAccount.id.in_(filters.include_ids))
    if filters.totp == "yes":
        stmt = stmt.where(GmailAccount.totp_secret_encrypted != "")
    elif filters.totp == "no":
        stmt = stmt.where(GmailAccount.totp_secret_encrypted == "")
    return stmt


def list_accounts(db: Session, filters: GmailFilter, page: int = 1) -> Page:
    return paginate(db, _filtered(filters).order_by(GmailAccount.id.desc()), page)


def filtered_ids(db: Session, filters: GmailFilter) -> list[int]:
    stmt = _filtered(filters).with_only_columns(GmailAccount.id).order_by(GmailAccount.id)
    return list(db.scalars(stmt))
