"""D34: what profiles adds to /gmail, through gmail-accounts' `AccountExtension`.

gmail-accounts never imports profiles; profiles registers this once per process (the functions
read the database they are given and hold no state, like the usage counters).
"""

import logging
from dataclasses import dataclass, field, replace
from typing import Any

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.gmail_accounts.service import (
    AccountExtension,
    CreatedAccount,
    DeletePlan,
    ExtContext,
    ExtFormError,
    ExtNote,
    FormValues,
    GmailActionError,
    RowInfo,
)
from app.modules.profiles import autosetup
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.profiles.permissions import PROFILES_MANAGE, PROFILES_VIEW
from app.modules.profiles.service import (
    ProfileActionError,
    blocked_reason,
    delete_profile,
    taken_gmail_ids,
)
from app.modules.proxies import checker
from app.modules.proxies import service as proxy_service
from app.modules.proxies.checker import AUTO, CheckResult
from app.modules.proxies.parsing import ParsedProxy, ProxyLineError, parse_line, parse_many
from app.modules.proxies.permissions import PROXIES_MANAGE

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GmailProfile:
    """The profile holding one account, as its cell shows it."""

    profile_id: int
    profile_name: str
    gmail_count: int
    proxy_label: str  # "" without a proxy
    proxy_country: str
    proxy_failed: bool


def rows(db: Session, account_ids: list[int]) -> dict[int, RowInfo]:
    """The profile of each account that has one (two queries and one lookup per page)."""
    if not account_ids:
        return {}
    links = db.execute(
        select(ProfileGmailAccount.gmail_account_id, Profile)
        .join(Profile, Profile.id == ProfileGmailAccount.profile_id)
        .where(ProfileGmailAccount.gmail_account_id.in_(account_ids))
    ).all()
    profile_ids = {profile.id for _gmail_id, profile in links}
    counts: dict[int, int] = {
        profile_id: count
        for profile_id, count in db.execute(
            select(ProfileGmailAccount.profile_id, func.count())
            .where(ProfileGmailAccount.profile_id.in_(profile_ids))
            .group_by(ProfileGmailAccount.profile_id)
        )
    }
    proxies = proxy_service.get_proxies(
        db, [profile.proxy_id for _gmail_id, profile in links if profile.proxy_id]
    )
    emails = {i: a.email for i, a in gmail_service.get_accounts(db, account_ids).items()}
    found: dict[int, RowInfo] = {}
    for gmail_id, profile in links:
        proxy = proxies.get(profile.proxy_id) if profile.proxy_id else None
        own = counts.get(profile.id, 1) == 1
        found[gmail_id] = RowInfo(
            GmailProfile(
                profile_id=profile.id,
                profile_name=profile.name,
                gmail_count=counts.get(profile.id, 1),
                proxy_label=proxy.label if proxy else "",
                proxy_country=(proxy.country_code or "") if proxy else "",
                proxy_failed=proxy is not None and proxy.status == "error",
            ),
            delete_confirm=(
                DELETE_CONFIRM.format(email=emails.get(gmail_id, ""), name=profile.name)
                if own
                else None
            ),
        )
    return found


DELETE_CONFIRM = "Xóa {email} và profile “{name}” (cả thư mục dữ liệu, cookie)?"
BULK_DELETE_NOTE = (
    "Gmail có profile riêng (chỉ giữ Gmail đó) bị xóa cùng profile, cả thư mục dữ liệu và cookie."
)
SHARED = "Tài khoản {email} thuộc profile “{name}” có {count} Gmail. Gỡ khỏi profile trước khi xóa."


def before_delete(ctx: ExtContext, db: Session, account: GmailAccount) -> DeletePlan:
    """A profile holding only this account goes with it; a shared or open one keeps it."""
    profile = db.scalar(
        select(Profile)
        .join(ProfileGmailAccount, ProfileGmailAccount.profile_id == Profile.id)
        .where(ProfileGmailAccount.gmail_account_id == account.id)
    )
    if profile is None:
        return DeletePlan.allow()
    count = len(profile.gmail_links)
    if count > 1:
        return DeletePlan.refuse(SHARED.format(email=account.email, name=profile.name, count=count))
    if reason := blocked_reason(profile.id):
        return DeletePlan.refuse(reason)

    def run(session: Session) -> None:
        try:
            delete_profile(session, ctx.state.settings, profile)
        except ProfileActionError as error:  # opened meanwhile
            raise GmailActionError(error.message) from None

    return DeletePlan.also(f"profile “{profile.name}”", "profile riêng", run)


# ---------- the "Profile và proxy" part of the add form ----------

MODES = ("auto", "pick", "paste", "none")


@dataclass(frozen=True, slots=True)
class SetupChoice:
    """What the form part asked for, checked before the account is saved."""

    mode: str  # one of MODES
    proxy_id: int | None = None  # "pick", or "paste" of a proxy already stored
    new_proxy: ParsedProxy | None = field(default=None, repr=False)  # "paste" of a new one
    check: CheckResult | None = None  # its check, done before the account is saved


def _int(value: Any) -> int | None:
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None


async def prepare(ctx: ExtContext, values: FormValues) -> SetupChoice | None:
    """None when the part is switched off (the account alone is saved, as before D34)."""
    if not values.get("auto_profile"):
        return None
    mode = str(values.get("proxy_mode", "auto"))
    if mode not in MODES:
        raise ExtFormError({"proxy_mode": "Chọn một cách gắn proxy."})
    if mode == "paste":
        return await _prepare_paste(ctx, str(values.get("proxy_line", "")))
    if mode != "pick":
        return SetupChoice(mode)
    proxy_id = _int(values.get("proxy_id"))

    def exists() -> bool:
        with ctx.state.sessionmaker() as db:
            return proxy_id is not None and proxy_service.get_proxy(db, proxy_id) is not None

    if not await run_in_threadpool(exists):
        raise ExtFormError({"proxy_id": "Chọn một proxy trong kho."})
    return SetupChoice("pick", proxy_id)


async def _prepare_paste(ctx: ExtContext, line: str) -> SetupChoice:
    """A stored proxy is reused as is; a new one gets its type found (or checked) right now."""
    if PROXIES_MANAGE not in ctx.permissions:
        raise HTTPException(status_code=403)  # the choice is not offered without it
    if not line.strip():
        raise ExtFormError({"proxy_line": "Dán một dòng proxy."})
    try:
        item = parse_line(line, AUTO)
    except ProxyLineError as error:
        raise ExtFormError({"proxy_line": str(error)}) from None

    def stored() -> int | None:
        scheme = None if item.scheme == AUTO else item.scheme
        with ctx.state.sessionmaker() as db:
            found = proxy_service.find_existing(db, item.host, item.port, item.username, scheme)
            return found.id if found is not None else None

    if (found := await run_in_threadpool(stored)) is not None:
        return SetupChoice("paste", proxy_id=found)
    settings, geoip = ctx.state.settings, getattr(ctx.state, "geoip", None)
    if item.scheme == AUTO:
        scheme, result = await checker.detect_scheme(
            item.host,
            item.port,
            item.username,
            item.password,
            url=settings.proxy_check_url,
            timeout=settings.proxy_check_timeout,
            geoip=geoip,
        )
        if scheme is None:
            raise ExtFormError({"proxy_line": result.error or checker.NOT_DETECTED})
        return SetupChoice("paste", new_proxy=replace(item, scheme=scheme), check=result)
    result = await checker.check(
        proxy_service.endpoint_url_of(item),
        url=settings.proxy_check_url,
        timeout=settings.proxy_check_timeout,
        geoip=geoip,
    )
    return SetupChoice("paste", new_proxy=item, check=result)


async def after_create(
    ctx: ExtContext, account: CreatedAccount, choice: SetupChoice | None
) -> list[ExtNote]:
    """Make the account's profile with the proxy it asked for; notes for the toast."""
    if choice is None:
        return []
    proxy_id = await autosetup.pick_live(ctx.state) if choice.mode == "auto" else choice.proxy_id
    generator = getattr(ctx.state, "fingerprint_generator", None)

    def make() -> list[ExtNote]:
        nonlocal proxy_id
        with ctx.state.sessionmaker() as db:
            gmail = gmail_service.get_account(db, account.id)
            if gmail is None:  # deleted meanwhile
                return []
            if choice.new_proxy is not None:
                pasted = proxy_service.add_parsed(db, ctx.state.cipher, choice.new_proxy)
                if choice.check is not None:
                    proxy_service.apply_check_result(db, pasted, choice.check)
                proxy_id = pasted.id
            try:
                profile = autosetup.create_for_gmail(
                    db, ctx.state.settings, ctx.actor, gmail, proxy_id, generator
                )
            except Exception as error:  # the account stays; the row offers "Tạo profile"
                db.rollback()
                logger.exception("Cannot make the profile of the new Gmail %s", account.id)
                reason = autosetup.failure_reason(error)
                return [ExtNote(f"Chưa tạo được profile: {reason} {RETRY}", warning=True)]
            notes = [ExtNote(f"profile “{profile.name}”")]
            proxy = proxy_service.get_proxy(db, proxy_id) if proxy_id is not None else None
            if proxy is not None:
                notes.append(ExtNote(autosetup.proxy_text(proxy)))
                if choice.check is not None and not choice.check.ok:
                    text = FAILED_PASTED.format(label=proxy.label, reason=choice.check.error)
                    notes.append(ExtNote(text, warning=True))
                elif proxy.status == "error":
                    notes.append(ExtNote(FAILED_PROXY.format(label=proxy.label), warning=True))
            elif choice.mode == "auto":
                notes.append(
                    ExtNote(autosetup.NO_LIVE_PROXY.format(name=profile.name), warning=True)
                )
            return notes

    return await run_in_threadpool(make)


# about 180 ms of Camoucat per profile: 100 keeps one paste near 20 s (user, 2026-12-26)
IMPORT_PROFILE_LIMIT = 100
OVER_LIMIT = (
    "Còn {count} Gmail chưa có profile (mỗi lần nhập tự tạo tối đa {limit} profile): "
    "lọc Profile “Chưa có” rồi bấm Tạo profile đã chọn."
)


def after_import(ctx: ExtContext, added_ids: list[int], values: FormValues) -> list[str]:
    """A profile with a live proxy for each new account (the last check decides: no new check)."""
    if not values.get("auto_profile_import"):
        return []
    generator = getattr(ctx.state, "fingerprint_generator", None)
    limit = IMPORT_PROFILE_LIMIT
    chosen, rest = added_ids[:limit], added_ids[limit:]
    with ctx.state.sessionmaker() as db:
        result = autosetup.create_for_gmails(db, ctx.state.settings, ctx.actor, chosen, generator)
        if isinstance(ctx.prepared, PastedProxies):  # D35: which proxy each one got
            ctx.prepared.made = result.made
            used = {made.proxy_id for made in result.made if made.proxy_id is not None}
            ctx.prepared.proxy_labels = {
                proxy.id: " · ".join(filter(None, [proxy.label, proxy.country_code]))
                for proxy in proxy_service.get_proxies(db, used).values()
            }
    line = f"Tạo {len(result.made)} profile"
    if result.without_proxy:
        line += f"; {result.without_proxy} profile chưa có proxy (hết proxy sống)"
    lines = [line + "."]
    if result.failed:
        shown = "; ".join(f"{email}: {reason}" for _gmail_id, email, reason in result.failed[:5])
        more = f" và {len(result.failed) - 5} Gmail khác" if len(result.failed) > 5 else ""
        lines.append(f"Không tạo được profile cho {shown}{more}. {RETRY}")
    if rest:
        lines.append(OVER_LIMIT.format(count=len(rest), limit=limit))
    return lines


# ---------- D35: proxies pasted beside the accounts ----------


@dataclass(slots=True)
class PastedProxies:
    """What the proxy box of the import panel did (None: left empty); after_import adds which
    proxy each new account got, for the result panel."""

    proxies: proxy_service.ImportResult | None = None
    errors: list[tuple[int, str, str]] = field(default_factory=list)  # never a password
    made: list[autosetup.Made] = field(default_factory=list)
    proxy_labels: dict[int, str] = field(default_factory=dict)  # proxy id -> "host:port · US"

    def is_new(self, proxy_id: int | None) -> bool:
        return self.proxies is not None and proxy_id in self.proxies.new_ids


BAD_HOST = "Host không hợp lệ"


async def prepare_import(ctx: ExtContext, values: FormValues) -> PastedProxies:
    """Store and check the pasted proxies before any account is saved, so the live ones are
    handed out to the new accounts (D35). An empty box still gets the table of which proxy each
    new account got."""
    text = str(values.get("proxy_text", ""))
    if not text.strip():
        return PastedProxies()
    if PROXIES_MANAGE not in ctx.permissions:
        raise HTTPException(status_code=403)  # the box is not offered without it
    try:
        parsed = parse_many(text, AUTO)
    except ProxyLineError as error:  # over the line limit: nothing is stored
        raise ExtFormError({"proxy_text": str(error)}) from error
    unreadable = {number for number, _line, _reason in parsed.errors}
    result = await proxy_service.import_and_check(ctx.state, parsed, check_known_schemes=True)
    return PastedProxies(result, [_safe_error(e, unreadable) for e in result.errors])


def _safe_error(error: tuple[int, str, str], unreadable: set[int]) -> tuple[int, str, str]:
    """A line that could not be read is shown by its number only: it may hold a password."""
    number, _line, reason = error
    if number not in unreadable:
        return error  # a proxy whose type was not found: labelled host:port by import_and_check
    if reason.startswith(BAD_HOST):
        reason = f"{BAD_HOST}."
    return number, "", reason


RETRY = "Bấm Tạo profile ở dòng của Gmail để thử lại."
FAILED_PASTED = "Proxy {label} đang lỗi: {reason}. Profile vẫn dùng proxy này."
FAILED_PROXY = (
    "Proxy {label} đang lỗi ở lần kiểm tra gần nhất, trình duyệt sẽ không mở được qua nó "
    "cho tới khi proxy chạy lại."
)


EXTENSION = AccountExtension(
    view_permission=PROFILES_VIEW,
    manage_permission=PROFILES_MANAGE,
    header="Profile",
    cell_template="profiles/_gmail_cell.html",
    bulk_template="profiles/_gmail_bulk.html",
    rows=rows,
    filter_param="profile",
    filter_label="Profile",
    held_ids=taken_gmail_ids,
    form_template="profiles/_gmail_setup.html",
    prepare=prepare,
    after_create=after_create,
    import_template="profiles/_gmail_import_option.html",
    after_import=after_import,
    import_input_template="profiles/_gmail_import_proxies.html",
    import_input_fields=("proxy_text",),
    prepare_import=prepare_import,
    import_result_template="profiles/_gmail_import_result.html",
    before_delete=before_delete,
    bulk_delete_note=BULK_DELETE_NOTE,
)

_registered = False


def register_once() -> None:
    global _registered
    if _registered:
        return
    gmail_service.register_extension(EXTENSION)
    _registered = True
