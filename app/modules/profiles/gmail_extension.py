"""D34: what profiles adds to /gmail, through gmail-accounts' `AccountExtension`.

gmail-accounts never imports profiles; profiles registers this once per process (the functions
read the database they are given and hold no state, like the usage counters).
"""

import logging
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.service import (
    AccountExtension,
    CreatedAccount,
    ExtContext,
    ExtFormError,
    ExtNote,
    FormValues,
    RowInfo,
)
from app.modules.profiles import autosetup
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.profiles.permissions import PROFILES_MANAGE, PROFILES_VIEW
from app.modules.profiles.service import taken_gmail_ids
from app.modules.proxies import service as proxy_service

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
    found: dict[int, RowInfo] = {}
    for gmail_id, profile in links:
        proxy = proxies.get(profile.proxy_id) if profile.proxy_id else None
        found[gmail_id] = RowInfo(
            GmailProfile(
                profile_id=profile.id,
                profile_name=profile.name,
                gmail_count=counts.get(profile.id, 1),
                proxy_label=proxy.label if proxy else "",
                proxy_country=(proxy.country_code or "") if proxy else "",
                proxy_failed=proxy is not None and proxy.status == "error",
            )
        )
    return found


# ---------- the "Profile và proxy" part of the add form ----------

MODES = ("auto", "pick", "paste", "none")


@dataclass(frozen=True, slots=True)
class SetupChoice:
    """What the form part asked for, checked before the account is saved."""

    mode: str  # one of MODES
    proxy_id: int | None = None  # "pick" (and "paste" once the line is resolved)


def _int(value: Any) -> int | None:
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None


async def prepare(ctx: ExtContext, values: FormValues) -> SetupChoice | None:
    """None when the part is switched off (the account alone is saved, as before D34)."""
    if not values.get("auto_profile"):
        return None
    mode = str(values.get("proxy_mode", "auto"))
    if mode not in MODES or mode == "paste":
        raise ExtFormError({"proxy_mode": "Chọn một cách gắn proxy."})
    if mode != "pick":
        return SetupChoice(mode)
    proxy_id = _int(values.get("proxy_id"))

    def exists() -> bool:
        with ctx.state.sessionmaker() as db:
            return proxy_id is not None and proxy_service.get_proxy(db, proxy_id) is not None

    if not await run_in_threadpool(exists):
        raise ExtFormError({"proxy_id": "Chọn một proxy trong kho."})
    return SetupChoice("pick", proxy_id)


async def after_create(
    ctx: ExtContext, account: CreatedAccount, choice: SetupChoice | None
) -> list[ExtNote]:
    """Make the account's profile with the proxy it asked for; notes for the toast."""
    if choice is None:
        return []
    proxy_id = await autosetup.pick_live(ctx.state) if choice.mode == "auto" else choice.proxy_id
    generator = getattr(ctx.state, "fingerprint_generator", None)

    def make() -> list[ExtNote]:
        with ctx.state.sessionmaker() as db:
            gmail = gmail_service.get_account(db, account.id)
            if gmail is None:  # deleted meanwhile
                return []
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
                if proxy.status == "error":
                    notes.append(ExtNote(FAILED_PROXY.format(label=proxy.label), warning=True))
            elif choice.mode == "auto":
                notes.append(
                    ExtNote(autosetup.NO_LIVE_PROXY.format(name=profile.name), warning=True)
                )
            return notes

    return await run_in_threadpool(make)


RETRY = "Bấm Tạo profile ở dòng của Gmail để thử lại."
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
)

_registered = False


def register_once() -> None:
    global _registered
    if _registered:
        return
    gmail_service.register_extension(EXTENSION)
    _registered = True
