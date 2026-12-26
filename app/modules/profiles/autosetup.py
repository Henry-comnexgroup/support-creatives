"""D34: a profile of its own for a Gmail account, with a live proxy picked for it.

Adding a Gmail account is enough to use it in chat: the account gets a profile named after it
(Linux, a new fingerprint, only this account) and a proxy that passed its last check, the one
the fewest Gmail accounts reach (D35: counted by account, not by profile). Kept out of service.py
on purpose: the Muse branch edits that file.
"""

import asyncio
import itertools
import logging
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity.models import User
from app.modules.profiles import fingerprint
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.profiles.service import (
    MAX_NAME,
    ProfileForm,
    ProfileFormError,
    create_profile,
    profile_gmail_ids,
    taken_gmail_ids,
    update_profile,
)
from app.modules.proxies import checker
from app.modules.proxies import service as proxy_service
from app.modules.proxies.models import Proxy

logger = logging.getLogger(__name__)

AUTO_NOTE = "Tạo tự động khi thêm Gmail"
SKIPPED_COUNTRIES = frozenset({"VN"})  # Muse refuses Vietnamese IPs (D32); pick them by hand
NO_LIVE_PROXY = (
    "Chưa có proxy sống còn chỗ nên profile “{name}” chưa có proxy. "
    "Kiểm tra lại hoặc thêm proxy ở trang Proxy rồi bấm Gắn proxy."
)


# ---------- which proxy ----------


@dataclass(frozen=True, slots=True)
class Candidate:
    """A live proxy and how many Gmail accounts already reach it through their profile.

    `subnet` is the /24 of its exit IP, and `subnet_users` the Gmail accounts reaching the other
    proxies of that /24 (antidetect-audit F2: sites link accounts by the block too).
    """

    proxy_id: int
    users: int
    latency_ms: int | None = None
    country_code: str | None = None
    subnet: str | None = None
    subnet_users: int = 0


def _usable(
    candidates: Iterable[Candidate], countries: frozenset[str] = frozenset()
) -> list[Candidate]:
    """Never Vietnamese; with `countries` (SC_PROXY_EXIT_COUNTRIES, D40) only those exit countries,
    so a proxy whose country is not known yet is left out too."""
    return [
        c
        for c in candidates
        if (code := (c.country_code or "").upper()) not in SKIPPED_COUNTRIES
        and (not countries or code in countries)
    ]


def _key(users: int, neighbours: int, candidate: Candidate) -> tuple[int, int, bool, int, int]:
    latency = candidate.latency_ms
    return (users + neighbours, users, latency is None, latency or 0, candidate.proxy_id)


def _has_room(users: int, cap: int | None) -> bool:
    return cap is None or users < cap


def rank(
    candidates: Iterable[Candidate], cap: int | None = None, countries: frozenset[str] = frozenset()
) -> list[Candidate]:
    """Best first: fewest accounts on it and its /24, then on it alone, faster, older. Never
    Vietnamese; never a proxy that already has `cap` accounts (SC_MAX_GMAIL_PER_PROXY); only the
    `countries` given (SC_PROXY_EXIT_COUNTRIES)."""
    usable = [c for c in _usable(candidates, countries) if _has_room(c.users, cap)]
    return sorted(usable, key=lambda c: _key(c.users, c.subnet_users, c))


def pick_proxies(
    candidates: Iterable[Candidate],
    count: int,
    cap: int | None = None,
    countries: frozenset[str] = frozenset(),
) -> list[int | None]:
    """A proxy for each of `count` new profiles, spread so the least used one fills up first.

    Each pick counts on the proxy and on the others of its /24. Once every proxy has `cap`
    accounts, the rest get None (no proxy), as when there is no live proxy at all.
    """
    pool = _usable(candidates, countries)
    users = {c.proxy_id: c.users for c in pool}
    neighbours = {c.proxy_id: c.subnet_users for c in pool}
    picked: list[int | None] = []
    for _ in range(count):
        open_ = [c for c in pool if _has_room(users[c.proxy_id], cap)]
        if not open_:
            picked.append(None)
            continue
        best = min(open_, key=lambda c: _key(users[c.proxy_id], neighbours[c.proxy_id], c))
        picked.append(best.proxy_id)
        users[best.proxy_id] += 1
        for other in pool:
            if other is not best and best.subnet is not None and other.subnet == best.subnet:
                neighbours[other.proxy_id] += 1
    return picked


def load_candidates(db: Session) -> list[Candidate]:
    """Every live proxy with the number of Gmail accounts in the profiles that use it, and the
    number reaching the other proxies (live or not) of its /24.

    A profile holding no account adds nothing: its proxy still has "no Gmail on it" (D35).
    """
    stmt = (
        select(Profile.proxy_id, func.count())
        .join(ProfileGmailAccount, ProfileGmailAccount.profile_id == Profile.id)
        .where(Profile.proxy_id.is_not(None))
        .group_by(Profile.proxy_id)
    )
    users: dict[int, int] = {proxy_id: count for proxy_id, count in db.execute(stmt)}
    per_subnet: Counter[str] = Counter()
    for proxy_id, proxy in proxy_service.get_proxies(db, list(users)).items():
        if subnet := proxy_service.subnet_of(proxy.exit_ip):
            per_subnet[subnet] += users[proxy_id]
    candidates = []
    for proxy in proxy_service.alive_proxies(db):
        own = users.get(proxy.id, 0)
        subnet = proxy_service.subnet_of(proxy.exit_ip)
        candidates.append(
            Candidate(
                proxy.id,
                own,
                proxy.latency_ms,
                proxy.country_code,
                subnet,
                per_subnet[subnet] - own if subnet else 0,
            )
        )
    return candidates


LIVE_TRIES = 3


class Unchecked:
    """No proxy was checked beforehand: pick by the last check."""


UNCHECKED = Unchecked()


async def pick_live(state: Any) -> int | None:
    """For work on one account: check the top three candidates at once, keep the best live one.

    Waits at most one SC_PROXY_CHECK_TIMEOUT. Every result is saved like the "Kiểm tra" button,
    so a proxy that failed turns "Lỗi" and is not picked again.
    """

    def load() -> list[tuple[int, str]]:
        with state.sessionmaker() as db:
            settings = state.settings
            top = rank(load_candidates(db), settings.max_gmail_per_proxy, settings.exit_countries)
            top = top[:LIVE_TRIES]
            proxies = proxy_service.get_proxies(db, [c.proxy_id for c in top])
            return [
                (c.proxy_id, proxy_service.proxy_url(proxies[c.proxy_id], state.cipher))
                for c in top
                if c.proxy_id in proxies
            ]

    top = await run_in_threadpool(load)
    if not top:
        return None
    settings = state.settings
    results = await asyncio.gather(
        *(
            checker.check(
                url,
                url=settings.proxy_check_url,
                timeout=settings.proxy_check_timeout,
                geoip=getattr(state, "geoip", None),
            )
            for _proxy_id, url in top
        )
    )

    def save() -> None:
        with state.sessionmaker() as db:
            for (proxy_id, _url), result in zip(top, results, strict=True):
                proxy = proxy_service.get_proxy(db, proxy_id)
                if proxy is not None:
                    proxy_service.apply_check_result(db, proxy, result)

    await run_in_threadpool(save)
    return next(
        (proxy_id for (proxy_id, _url), result in zip(top, results, strict=True) if result.ok),
        None,
    )


# ---------- the profile ----------


def free_name(db: Session, email: str) -> str:
    """The email, or 'email (2)', 'email (3)'... the first name no profile has."""
    for n in itertools.count(1):
        suffix = "" if n == 1 else f" ({n})"
        candidate = email[: MAX_NAME - len(suffix)].rstrip() + suffix
        if db.scalar(select(Profile.id).where(Profile.name_key == candidate.lower())) is None:
            return candidate
    raise AssertionError("unreachable")


def create_for_gmail(
    db: Session,
    settings: Settings,
    actor: User,
    account: GmailAccount,
    proxy_id: int | None,
    generator: fingerprint.Generator | None = None,
) -> Profile:
    """A profile of its own for this account, as if made by hand on /profiles."""
    form = ProfileForm(
        name=free_name(db, account.email),
        proxy_id=proxy_id,
        gmail_ids=[account.id],
        notes=AUTO_NOTE,
    )
    return create_profile(db, settings, actor, form, generator)


def attach_proxy(
    db: Session, profile: Profile, proxy_id: int, max_gmail_per_proxy: int | None = None
) -> None:
    """Give a profile without a proxy this one; name, notes and accounts stay. Refused
    (ProfileFormError) when the proxy would carry more than `max_gmail_per_proxy` Gmail."""
    form = ProfileForm(profile.name, proxy_id, profile_gmail_ids(profile), profile.notes)
    update_profile(db, profile, form, max_gmail_per_proxy=max_gmail_per_proxy)


def failure_reason(error: Exception) -> str:
    """What the user reads when a profile could not be made."""
    if isinstance(error, ProfileFormError):
        return " ".join(error.errors.values())
    return "Không tạo được profile, xem log của máy chủ."


@dataclass(frozen=True, slots=True)
class Made:
    gmail_id: int
    email: str
    profile_id: int
    profile_name: str
    proxy_id: int | None


@dataclass(slots=True)
class SetupResult:
    made: list[Made] = field(default_factory=list)
    skipped: int = 0  # the account already had a profile
    failed: list[tuple[int, str, str]] = field(default_factory=list)  # (gmail id, email, reason)

    @property
    def without_proxy(self) -> int:
        return sum(1 for made in self.made if made.proxy_id is None)


def proxy_text(proxy: Proxy) -> str:
    """'proxy US 203.0.113.5': its country and exit IP, or its name before the first check."""
    parts = [proxy.country_code or "", proxy.exit_ip or proxy.label]
    return "proxy " + " ".join(part for part in parts if part)


def summary(db: Session, result: SetupResult) -> tuple[str, str]:
    """The toast for a run: (message, tone)."""
    made, failed = result.made, result.failed
    if len(made) == 1 and not failed and not result.skipped:
        one = made[0]
        if one.proxy_id is None:
            warning = NO_LIVE_PROXY.format(name=one.profile_name)
            return f"Đã tạo profile “{one.profile_name}”. {warning}", "info"
        proxy = proxy_service.get_proxy(db, one.proxy_id)
        text = f" · {proxy_text(proxy)}" if proxy is not None else ""
        return f"Đã tạo profile “{one.profile_name}”{text}.", "success"
    if not made and not failed:
        return "Gmail đã chọn đều đã có profile.", "info"
    parts: list[str] = []
    if made:
        parts.append(f"Đã tạo {len(made)} profile.")
    if result.skipped:
        parts.append(f"Bỏ qua {result.skipped} Gmail đã có profile.")
    if result.without_proxy:
        parts.append(
            f"{result.without_proxy} profile chưa có proxy vì hết proxy sống còn chỗ: "
            "kiểm tra lại hoặc thêm proxy ở trang Proxy rồi bấm Gắn proxy."
        )
    if failed:
        shown = "; ".join(f"{email}: {reason}" for _gmail_id, email, reason in failed[:5])
        more = f" và {len(failed) - 5} Gmail khác" if len(failed) > 5 else ""
        parts.append(f"Không tạo được profile cho {shown}{more}.")
    tone = "success" if not failed and not result.without_proxy else "info"
    return " ".join(parts), tone if made else "error"


def create_for_gmails(
    db: Session,
    settings: Settings,
    actor: User,
    gmail_ids: Sequence[int],
    generator: fingerprint.Generator | None = None,
    *,
    checked: int | Unchecked | None = UNCHECKED,
) -> SetupResult:
    """A profile for each account that has none, proxies spread over the live ones.

    Uses the status each proxy got at its last check (no new check: there may be hundreds),
    unless the caller checked one already with `pick_live` (`checked`: its pick, None for none).
    One account failing is recorded and the others go on.
    """
    result = SetupResult()
    wanted = list(dict.fromkeys(gmail_ids))
    accounts = gmail_service.get_accounts(db, wanted)
    taken = taken_gmail_ids(db)
    todo = [accounts[i] for i in wanted if i in accounts and i not in taken]
    result.skipped = sum(1 for i in wanted if i in taken)
    if isinstance(checked, Unchecked) or len(todo) != 1:
        proxies = pick_proxies(
            load_candidates(db), len(todo), settings.max_gmail_per_proxy, settings.exit_countries
        )
    else:
        proxies = [checked]
    for account, proxy_id in zip(todo, proxies, strict=True):
        gmail_id, email = account.id, account.email
        try:
            profile = create_for_gmail(db, settings, actor, account, proxy_id, generator)
        except Exception as error:  # one account must not stop the batch
            db.rollback()
            logger.exception("Cannot make a profile for Gmail %s", gmail_id)
            result.failed.append((gmail_id, email, failure_reason(error)))
            continue
        result.made.append(Made(gmail_id, email, profile.id, profile.name, proxy_id))
    return result
