"""D34: a profile of its own for a Gmail account, with a live proxy picked for it.

Adding a Gmail account is enough to use it in chat: the account gets a profile named after it
(Windows, a new fingerprint, only this account) and a proxy that passed its last check, the one
the fewest profiles use. Kept out of service.py on purpose: the Muse branch edits that file.
"""

import heapq
import itertools
import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity.models import User
from app.modules.profiles import fingerprint
from app.modules.profiles.models import Profile
from app.modules.profiles.service import (
    MAX_NAME,
    ProfileForm,
    ProfileFormError,
    create_profile,
    taken_gmail_ids,
)
from app.modules.proxies import service as proxy_service

logger = logging.getLogger(__name__)

AUTO_NOTE = "Tạo tự động khi thêm Gmail"
AUTO_OS = "windows"
SKIPPED_COUNTRIES = frozenset({"VN"})  # Muse refuses Vietnamese IPs (D32); pick them by hand
NO_LIVE_PROXY = (
    "Chưa có proxy sống nên profile “{name}” chưa có proxy. "
    "Kiểm tra lại proxy ở trang Proxy rồi bấm Gắn proxy."
)


# ---------- which proxy ----------


@dataclass(frozen=True, slots=True)
class Candidate:
    """A live proxy and how many profiles already use it."""

    proxy_id: int
    users: int
    latency_ms: int | None = None
    country_code: str | None = None


def _usable(candidates: Iterable[Candidate]) -> list[Candidate]:
    return [c for c in candidates if (c.country_code or "").upper() not in SKIPPED_COUNTRIES]


def _key(users: int, candidate: Candidate) -> tuple[int, bool, int, int]:
    latency = candidate.latency_ms
    return (users, latency is None, latency or 0, candidate.proxy_id)


def rank(candidates: Iterable[Candidate]) -> list[Candidate]:
    """Best first: unused, then fewest profiles, then faster, then older. Never Vietnamese."""
    return sorted(_usable(candidates), key=lambda c: _key(c.users, c))


def pick_proxies(candidates: Iterable[Candidate], count: int) -> list[int | None]:
    """A proxy for each of `count` new profiles, spread so the least used one fills up first."""
    heap = [(_key(c.users, c), c) for c in _usable(candidates)]
    if not heap:
        return [None] * count
    heapq.heapify(heap)
    picked: list[int | None] = []
    for _ in range(count):
        key, candidate = heapq.heappop(heap)
        picked.append(candidate.proxy_id)
        heapq.heappush(heap, (_key(key[0] + 1, candidate), candidate))
    return picked


def load_candidates(db: Session) -> list[Candidate]:
    """Every live proxy with the number of profiles that use it."""
    stmt = (
        select(Profile.proxy_id, func.count())
        .where(Profile.proxy_id.is_not(None))
        .group_by(Profile.proxy_id)
    )
    users: dict[int, int] = {proxy_id: count for proxy_id, count in db.execute(stmt)}
    return [
        Candidate(proxy.id, users.get(proxy.id, 0), proxy.latency_ms, proxy.country_code)
        for proxy in proxy_service.alive_proxies(db)
    ]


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
        os=AUTO_OS,
        proxy_id=proxy_id,
        gmail_ids=[account.id],
        notes=AUTO_NOTE,
    )
    return create_profile(db, settings, actor, form, generator)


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


def create_for_gmails(
    db: Session,
    settings: Settings,
    actor: User,
    gmail_ids: Sequence[int],
    generator: fingerprint.Generator | None = None,
) -> SetupResult:
    """A profile for each account that has none, proxies spread over the live ones.

    Uses the status each proxy got at its last check (no new check: there may be hundreds).
    One account failing is recorded and the others go on.
    """
    result = SetupResult()
    wanted = list(dict.fromkeys(gmail_ids))
    accounts = gmail_service.get_accounts(db, wanted)
    taken = taken_gmail_ids(db)
    todo = [accounts[i] for i in wanted if i in accounts and i not in taken]
    result.skipped = sum(1 for i in wanted if i in taken)
    proxies = pick_proxies(load_candidates(db), len(todo))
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
