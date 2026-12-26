"""Profiles: create, edit, delete, list; what other modules and the pages ask of them."""

import itertools
import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import Select, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import Settings
from app.crypto import Cipher
from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.profiles import fingerprint, storage
from app.modules.profiles.models import DEFAULT_OS, OSES, Profile, ProfileGmailAccount
from app.modules.proxies import service as proxy_service
from app.modules.proxies.models import Proxy
from app.pagination import Page, paginate
from app.text import search_key

logger = logging.getLogger(__name__)

MAX_NAME = 100
MAX_NOTES = 500
DeleteGuard = Callable[[int], str | None]
_delete_guards: list[DeleteGuard] = []
_after_delete: list[Callable[[int, Settings], None]] = []
_counters_registered = False


class ProfileFormError(Exception):
    """The form is wrong; `errors` maps a field name to the message shown under it."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


class ProfileActionError(Exception):
    """An action refused for a reason the user should read."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(slots=True)
class ProfileForm:
    name: str = ""
    proxy_id: int | None = None
    gmail_ids: list[int] = field(default_factory=list)
    notes: str = ""


@dataclass(frozen=True, slots=True)
class ProfileRow:
    profile: Profile
    proxy: Proxy | None
    emails: list[str]


@dataclass(frozen=True, slots=True)
class DeleteResult:
    deleted: int
    skipped: int
    warnings: int  # deleted, but the data folder could not be removed


# ---------- usage by other modules ----------


def proxy_users(db: Session, proxy_id: int) -> int:
    """How many profiles use this proxy."""
    stmt = select(func.count()).select_from(Profile).where(Profile.proxy_id == proxy_id)
    return db.scalar(stmt) or 0


def gmail_users(db: Session, account_id: int) -> int:
    """How many profiles hold this Gmail account (0 or 1)."""
    stmt = (
        select(func.count())
        .select_from(ProfileGmailAccount)
        .where(ProfileGmailAccount.gmail_account_id == account_id)
    )
    return db.scalar(stmt) or 0


def register_usage_counters() -> None:
    """Tell proxies and gmail-accounts what profiles use, so they refuse to delete it.

    The counters hold no state (they read the database they are given), so one registration
    per process serves every app, including the many apps a test run creates.
    """
    global _counters_registered
    if _counters_registered:
        return
    proxy_service.register_usage_counter(proxy_users)
    proxy_service.register_gmail_counter(gmail_by_proxy)
    gmail_service.register_usage_counter(gmail_users)
    _counters_registered = True


def register_delete_guard(guard: DeleteGuard) -> Callable[[], None]:
    """browser-runtime says why a profile cannot go (or be regenerated): e.g. it is open."""
    _delete_guards.append(guard)
    return lambda: _delete_guards.remove(guard)


def register_after_delete(callback: Callable[[int, Settings], None]) -> None:
    """Another module cleans up what it keeps for a profile once the profile is deleted."""
    _after_delete.append(callback)


def blocked_reason(profile_id: int) -> str | None:
    for guard in _delete_guards:
        if reason := guard(profile_id):
            return reason
    return None


# ---------- reading one ----------


def get_profile(db: Session, profile_id: int) -> Profile | None:
    return db.get(Profile, profile_id)


def profile_gmail_ids(profile: Profile) -> list[int]:
    return sorted(link.gmail_account_id for link in profile.gmail_links)


def gmail_profiles(db: Session, account_ids: Iterable[int] | None = None) -> dict[int, Profile]:
    """The profile holding each Gmail account (all accounts, or `account_ids`); unheld ones are
    left out. muse-login reads it to apply its rule (one Gmail per profile, a proxy)."""
    stmt = select(ProfileGmailAccount)
    if account_ids is not None:
        stmt = stmt.where(ProfileGmailAccount.gmail_account_id.in_(list(account_ids)))
    return {link.gmail_account_id: link.profile for link in db.scalars(stmt)}


# ---------- create / edit ----------


@dataclass(frozen=True, slots=True)
class _Clean:
    name: str
    notes: str
    proxy_id: int | None
    gmail_ids: list[int]


def _owners(db: Session, account_ids: list[int], exclude: int | None) -> dict[int, str]:
    """Account id -> name of the profile that holds it (other than `exclude`)."""
    stmt = (
        select(ProfileGmailAccount.gmail_account_id, Profile.name)
        .join(Profile, Profile.id == ProfileGmailAccount.profile_id)
        .where(ProfileGmailAccount.gmail_account_id.in_(account_ids))
    )
    if exclude is not None:
        stmt = stmt.where(ProfileGmailAccount.profile_id != exclude)
    return {account_id: name for account_id, name in db.execute(stmt)}


def proxy_gmail_count(db: Session, proxy_id: int, exclude_profile: int | None = None) -> int:
    """How many Gmail accounts reach this proxy through their profile (but `exclude_profile`)."""
    stmt = (
        select(func.count())
        .select_from(ProfileGmailAccount)
        .join(Profile, Profile.id == ProfileGmailAccount.profile_id)
        .where(Profile.proxy_id == proxy_id)
    )
    if exclude_profile is not None:
        stmt = stmt.where(Profile.id != exclude_profile)
    return db.scalar(stmt) or 0


def gmail_by_proxy(db: Session, proxy_ids: Iterable[int] | None = None) -> dict[int, int]:
    """Proxy id -> Gmail accounts reaching it (proxies no Gmail reaches are left out)."""
    stmt = (
        select(Profile.proxy_id, func.count())
        .join(ProfileGmailAccount, ProfileGmailAccount.profile_id == Profile.id)
        .where(Profile.proxy_id.is_not(None))
        .group_by(Profile.proxy_id)
    )
    if proxy_ids is not None:
        stmt = stmt.where(Profile.proxy_id.in_(list(proxy_ids)))
    return {proxy_id: count for proxy_id, count in db.execute(stmt)}


def _adds_to_proxy(form: ProfileForm, gmail_ids: list[int], profile: Profile | None) -> bool:
    """Whether this save puts more Gmail on the form's proxy than it already carries."""
    if form.proxy_id is None or not gmail_ids:
        return False
    if profile is None or profile.proxy_id != form.proxy_id:
        return True
    held = {link.gmail_account_id for link in profile.gmail_links}
    return bool(set(gmail_ids) - held)


def _check(
    db: Session,
    form: ProfileForm,
    profile: Profile | None,
    errors: dict[str, str],
    max_per_proxy: int | None = None,
) -> _Clean:
    name = form.name.strip()
    if not name:
        errors["name"] = "Nhập tên profile."
    elif len(name) > MAX_NAME:
        errors["name"] = f"Tên profile tối đa {MAX_NAME} ký tự."
    else:
        stmt = select(Profile.id).where(Profile.name_key == name.lower())
        if profile is not None:
            stmt = stmt.where(Profile.id != profile.id)
        if db.scalar(stmt) is not None:
            errors["name"] = "Tên profile này đã có."
    notes = form.notes.strip()
    if len(notes) > MAX_NOTES:
        errors["notes"] = f"Ghi chú tối đa {MAX_NOTES} ký tự."
    if form.proxy_id is not None and proxy_service.get_proxy(db, form.proxy_id) is None:
        errors["proxy_id"] = "Proxy này không còn trong kho."
    gmail_ids = list(dict.fromkeys(form.gmail_ids))
    if gmail_ids:
        found = gmail_service.get_accounts(db, gmail_ids)
        if len(found) != len(gmail_ids):
            errors["gmail_ids"] = "Có tài khoản Gmail không còn trong kho."
        else:
            taken = _owners(db, gmail_ids, profile.id if profile is not None else None)
            if taken:
                errors["gmail_ids"] = "; ".join(
                    f"{found[i].email} đang thuộc profile “{owner}”" for i, owner in taken.items()
                )
    # antidetect-audit F2: a proxy carries at most `max_per_proxy` Gmail. A save that adds none
    # (a rename on a proxy already over the cap from before the rule) is left alone.
    if (
        max_per_proxy is not None
        and form.proxy_id is not None
        and not errors.keys() & {"proxy_id", "gmail_ids"}
        and _adds_to_proxy(form, gmail_ids, profile)
    ):
        others = proxy_gmail_count(db, form.proxy_id, profile.id if profile is not None else None)
        after = others + len(gmail_ids)
        if after > max_per_proxy:
            on_it = profile is not None and profile.proxy_id == form.proxy_id
            now = others + (len(profile.gmail_links) if on_it and profile is not None else 0)
            errors["proxy_id"] = (
                f"Proxy này đã có {now} Gmail, lưu sẽ thành {after} "
                f"(tối đa {max_per_proxy} Gmail mỗi proxy)."
            )
    return _Clean(name, notes, form.proxy_id, gmail_ids)


def _commit_or_explain(
    db: Session,
    form: ProfileForm,
    profile: Profile | None,
    failed: IntegrityError,
    max_per_proxy: int | None = None,
) -> ProfileFormError:
    """Two people saving at once can slip past the checks; the database has the last word."""
    db.rollback()
    errors: dict[str, str] = {}
    _check(db, form, profile, errors, max_per_proxy)
    if errors:
        return ProfileFormError(errors)
    raise failed


def create_profile(
    db: Session,
    settings: Settings,
    actor: User,
    form: ProfileForm,
    generator: fingerprint.Generator | None = None,
) -> Profile:
    errors: dict[str, str] = {}
    cap = settings.max_gmail_per_proxy
    clean = _check(db, form, None, errors, cap)
    if errors:
        raise ProfileFormError(errors)

    profile = _new(clean, DEFAULT_OS, fingerprint.generate(DEFAULT_OS, generator), actor.id)
    profile.gmail_links = [ProfileGmailAccount(gmail_account_id=i) for i in clean.gmail_ids]
    db.add(profile)
    try:
        db.commit()
    except IntegrityError as failed:
        raise _commit_or_explain(db, form, None, failed, cap) from None
    _ensure_folder(settings, profile)
    return profile


def _new(clean: _Clean, os: str, fp: dict[str, Any], actor_id: int | None) -> Profile:
    summary = fingerprint.summarize(fp)
    return Profile(
        name=clean.name,
        name_key=clean.name.lower(),
        notes=clean.notes,
        os=os,
        fingerprint=fingerprint.pack(fp),
        user_agent=summary.user_agent,
        screen_width=summary.screen_width,
        screen_height=summary.screen_height,
        cpu_cores=summary.cpu_cores,
        gpu_renderer=summary.gpu_renderer,
        fingerprint_created_at=clock.now(),
        data_key=storage.new_key(),
        proxy_id=clean.proxy_id,
        created_by_id=actor_id,
    )


def _ensure_folder(settings: Settings, profile: Profile) -> None:
    """The folder is made after the commit; if that fails, opening the profile makes it again."""
    try:
        storage.ensure(settings.data_dir, profile.data_key)
    except OSError:
        logger.exception("Cannot create the data folder of profile %s", profile.id)


def update_profile(
    db: Session, profile: Profile, form: ProfileForm, *, max_gmail_per_proxy: int | None = None
) -> bool:
    """Save name, notes, proxy and accounts (never the system or the fingerprint).

    `max_gmail_per_proxy` (SC_MAX_GMAIL_PER_PROXY) refuses a save that puts more Gmail on the
    proxy; None checks nothing. True if anything changed.
    """
    errors: dict[str, str] = {}
    clean = _check(db, form, profile, errors, max_gmail_per_proxy)
    if errors:
        raise ProfileFormError(errors)

    keep = set(clean.gmail_ids)
    held = {link.gmail_account_id for link in profile.gmail_links}
    changed = (
        clean.name != profile.name
        or clean.notes != profile.notes
        or clean.proxy_id != profile.proxy_id
        or keep != held
    )
    if not changed:
        return False
    profile.name, profile.name_key, profile.notes = clean.name, clean.name.lower(), clean.notes
    profile.proxy_id = clean.proxy_id
    profile.gmail_links = [link for link in profile.gmail_links if link.gmail_account_id in keep]
    profile.gmail_links.extend(
        ProfileGmailAccount(gmail_account_id=i) for i in clean.gmail_ids if i not in held
    )
    profile.updated_at = clock.now()
    try:
        db.commit()
    except IntegrityError as failed:
        raise _commit_or_explain(db, form, profile, failed, max_gmail_per_proxy) from None
    return True


# ---------- delete ----------


def delete_profile(db: Session, settings: Settings, profile: Profile) -> str | None:
    """Delete the profile and its data folder.

    Returns a warning when the row is gone but the folder could not be removed.
    """
    if reason := blocked_reason(profile.id):
        raise ProfileActionError(reason)
    profile_id, key = profile.id, profile.data_key
    db.delete(profile)
    db.commit()
    try:
        storage.remove(settings.data_dir, key)
    except OSError:
        logger.exception("Cannot remove the data folder of the deleted profile %s", profile_id)
        return (
            "Đã xóa profile nhưng chưa xóa được thư mục dữ liệu của nó. Xóa thủ công trên máy chủ."
        )
    finally:
        for callback in _after_delete:
            try:
                callback(profile_id, settings)
            except Exception:  # the profile is gone; a failed clean-up must not undo that
                logger.exception("Clean-up after deleting profile %s failed", profile_id)
    return None


def delete_many(db: Session, settings: Settings, ids: list[int]) -> DeleteResult:
    deleted = skipped = warnings = 0
    for profile_id in dict.fromkeys(ids):
        profile = get_profile(db, profile_id)
        if profile is None:
            continue
        try:
            warning = delete_profile(db, settings, profile)
        except ProfileActionError:
            skipped += 1
            continue
        deleted += 1
        warnings += warning is not None
    return DeleteResult(deleted, skipped, warnings)


# ---------- listing ----------


@dataclass(frozen=True, slots=True)
class ProfileFilter:
    q: str = ""
    os: str = ""
    proxy: str = ""  # "has", "none" or "error" (its proxy failed the last check)

    def params(self) -> dict[str, str]:
        return {"q": self.q, "os": self.os, "proxy": self.proxy}


def _filtered(db: Session, filters: ProfileFilter) -> Select[tuple[Profile]]:
    stmt = select(Profile)
    if key := search_key(filters.q.strip()):
        matches = [
            func.sc_search_key(Profile.name).contains(key, autoescape=True),
            func.sc_search_key(Profile.notes).contains(key, autoescape=True),
        ]
        # proxies and Gmail are searched by their own modules, then matched by id
        if proxy_ids := proxy_service.filtered_ids(db, proxy_service.ProxyFilter(q=filters.q)):
            matches.append(Profile.proxy_id.in_(proxy_ids))
        if gmail_ids := gmail_service.filtered_ids(db, gmail_service.GmailFilter(q=filters.q)):
            matches.append(
                Profile.id.in_(
                    select(ProfileGmailAccount.profile_id).where(
                        ProfileGmailAccount.gmail_account_id.in_(gmail_ids)
                    )
                )
            )
        stmt = stmt.where(or_(*matches))
    if filters.os in OSES:
        stmt = stmt.where(Profile.os == filters.os)
    if filters.proxy == "has":
        stmt = stmt.where(Profile.proxy_id.is_not(None))
    elif filters.proxy == "none":
        stmt = stmt.where(Profile.proxy_id.is_(None))
    elif filters.proxy == "error":
        failed = proxy_service.filtered_ids(db, proxy_service.ProxyFilter(status="error"))
        stmt = stmt.where(Profile.proxy_id.in_(failed))
    return stmt


def list_profiles(db: Session, filters: ProfileFilter, page: int = 1) -> Page:
    """A page of ProfileRow, newest first, each with its proxy and the emails of its accounts."""
    result = paginate(db, _filtered(db, filters).order_by(Profile.id.desc()), page)
    profiles: list[Profile] = result.items
    proxies = proxy_service.get_proxies(db, [p.proxy_id for p in profiles if p.proxy_id])
    accounts: dict[int, GmailAccount] = gmail_service.get_accounts(
        db, [link.gmail_account_id for p in profiles for link in p.gmail_links]
    )
    rows = [
        ProfileRow(
            profile=p,
            proxy=proxies.get(p.proxy_id) if p.proxy_id else None,
            emails=sorted(accounts[link.gmail_account_id].email for link in p.gmail_links),
        )
        for p in profiles
    ]
    return Page(items=rows, total=result.total, number=result.number, per_page=result.per_page)


# ---------- clone, regenerate ----------

_COPY_SUFFIX = re.compile(r"\s*\(bản sao(?: \d+)?\)$")


def _copy_name(db: Session, name: str) -> str:
    """'<name> (bản sao)', then '(bản sao 2)', ... the first one not in use."""
    base = _COPY_SUFFIX.sub("", name).strip()
    for n in itertools.count(1):
        suffix = " (bản sao)" if n == 1 else f" (bản sao {n})"
        candidate = base[: MAX_NAME - len(suffix)].rstrip() + suffix
        if db.scalar(select(Profile.id).where(Profile.name_key == candidate.lower())) is None:
            return candidate
    raise AssertionError("unreachable")


def clone_profile(
    db: Session,
    settings: Settings,
    actor: User,
    profile: Profile,
    generator: fingerprint.Generator | None = None,
) -> Profile:
    """A new Linux profile with this one's proxy and notes: new fingerprint, empty folder, no Gmail.

    Two profiles sharing a fingerprint or cookies could be linked by the sites they visit, and
    an account belongs to one profile.
    """
    form = ProfileForm(
        name=_copy_name(db, profile.name),
        proxy_id=profile.proxy_id,
        notes=profile.notes,
    )
    return create_profile(db, settings, actor, form, generator)


def regenerate_fingerprint(
    db: Session, profile: Profile, generator: fingerprint.Generator | None = None
) -> None:
    """A new Linux fingerprint for the same data folder: sites will see another machine."""
    if reason := blocked_reason(profile.id):
        raise ProfileActionError(reason)
    fp = fingerprint.generate(DEFAULT_OS, generator)
    summary = fingerprint.summarize(fp)
    profile.os = DEFAULT_OS
    profile.fingerprint = fingerprint.pack(fp)
    profile.user_agent = summary.user_agent
    profile.screen_width, profile.screen_height = summary.screen_width, summary.screen_height
    profile.cpu_cores, profile.gpu_renderer = summary.cpu_cores, summary.gpu_renderer
    profile.fingerprint_created_at = clock.now()
    db.commit()


# ---------- what browser-runtime needs ----------


@dataclass(frozen=True, slots=True)
class LaunchSpec:
    profile_id: int
    fingerprint: dict[str, Any] = field(repr=False)
    os: str
    data_dir: Path
    proxy_id: int | None
    proxy: dict[str, str] | None = field(repr=False)  # as Playwright wants it, password included


def launch_spec(db: Session, cipher: Cipher, settings: Settings, profile: Profile) -> LaunchSpec:
    """Everything needed to open the profile's browser.

    The fingerprint is the stored one, unpacked afresh each time and never regenerated here.
    """
    proxy = proxy_service.get_proxy(db, profile.proxy_id) if profile.proxy_id else None
    return LaunchSpec(
        profile_id=profile.id,
        fingerprint=fingerprint.unpack(profile.fingerprint),
        os=profile.os,
        data_dir=storage.ensure(settings.data_dir, profile.data_key),
        proxy_id=profile.proxy_id,
        proxy=proxy_service.playwright_proxy(proxy, cipher) if proxy else None,
    )


def mark_opened(db: Session, profile_id: int) -> None:
    """Remember when the browser last opened (this is not an edit: `updated_at` stays)."""
    db.execute(
        update(Profile)
        .where(Profile.id == profile_id)
        .values(last_opened_at=clock.now(), updated_at=Profile.updated_at)
    )
    db.commit()


@dataclass(frozen=True, slots=True)
class RowExtension:
    """Templates browser-runtime adds to the profile table (each gets `row`)."""

    header: str
    cell: str
    actions: str = ""
    bulk: str = ""


_row_extensions: list[RowExtension] = []


def register_row_extension(extension: RowExtension) -> Callable[[], None]:
    _row_extensions.append(extension)
    return lambda: _row_extensions.remove(extension)


def row_extensions() -> list[RowExtension]:
    return list(_row_extensions)


# ---------- what the pickers offer ----------


def taken_gmail_ids(db: Session, exclude_profile: int | None = None) -> frozenset[int]:
    """Accounts held by a profile (other than `exclude_profile`): not on offer for another."""
    stmt = select(ProfileGmailAccount.gmail_account_id)
    if exclude_profile is not None:
        stmt = stmt.where(ProfileGmailAccount.profile_id != exclude_profile)
    return frozenset(db.scalars(stmt))
