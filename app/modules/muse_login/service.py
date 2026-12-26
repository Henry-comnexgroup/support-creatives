"""muse-login: the Muse session of each Gmail, on its own profile's browser (SPEC-muse-login).

Every call blocks (it waits for the browser): call it from a background thread, never from the
browser loop. One job at a time per Gmail: login, logout and reset share a lock. The database and
the XPath values are read before the browser is touched; cookies, passwords and proxy strings are
never logged.
"""

import contextlib
import logging
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any

from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.browser_runtime import service as browser
from app.modules.browser_runtime.runtime import BrowserRuntime
from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity import clock
from app.modules.muse_login import actions, pacing, recovery, states
from app.modules.muse_login import cookies as cookie_rules
from app.modules.muse_login.eligibility import Candidate, problem
from app.modules.muse_login.errors import ActionFailed as ActionFailed
from app.modules.muse_login.errors import Checkpoint as Checkpoint
from app.modules.muse_login.errors import LoginFailed as LoginFailed
from app.modules.muse_login.errors import NotEligible as NotEligible
from app.modules.muse_login.errors import NotLoggedIn as NotLoggedIn
from app.modules.muse_login.errors import RecoveryFailed as RecoveryFailed
from app.modules.muse_login.errors import UnknownErrorKind as UnknownErrorKind
from app.modules.muse_login.models import (
    BLOCK_KINDS,
    MAX_BLOCK_MESSAGE,
    MAX_STATE_MESSAGE,
    MuseAccountRow,
)
from app.modules.profiles import service as profiles
from app.modules.profiles.models import Profile
from app.modules.proxies import service as proxies
from app.modules.xpaths.service import get_xpaths

logger = logging.getLogger(__name__)

StageFn = Callable[[str], None]
OPEN_TIMEOUT = 90  # seconds for the browser to be running
CLOSE_TIMEOUT = 30  # seconds for a browser this module opened to be gone again
LOGIN_TIMEOUT = 150  # seconds for the login action, queueing behind other actions included
ACTION_TIMEOUT = 90  # seconds for a logout or reset action
TIMING = actions.Timing()  # the waits inside the actions; tests shorten them
GONE = "Gmail không còn"

_locks: dict[int, threading.Lock] = {}
_locks_guard = threading.Lock()


@dataclass(frozen=True)
class MuseAccount:
    """A Gmail that can be used for Muse, with its Muse state."""

    gmail_id: int
    email: str
    profile_id: int
    profile_name: str
    proxy_url: str = field(repr=False)  # for tool-muse only; never logged
    state: str
    state_label: str
    cookies_at: datetime | None
    blocked_until: datetime | None
    block_kind: str
    block_message: str

    @property
    def blocked(self) -> bool:
        return states.is_blocked(self.blocked_until, clock.now())


# ----- reading -----


def _row(db: Session, gmail_id: int) -> MuseAccountRow | None:
    return db.get(MuseAccountRow, gmail_id)


def _candidate(account: GmailAccount, profile: Profile | None) -> Candidate:
    return Candidate(
        gmail_id=account.id,
        email=account.email,
        status=account.status,
        profile_id=profile.id if profile is not None else None,
        profile_name=profile.name if profile is not None else "",
        profile_gmail_count=len(profile.gmail_links) if profile is not None else 0,
        proxy_id=profile.proxy_id if profile is not None else None,
    )


def _view(
    db: Session, cipher: Cipher, account: GmailAccount, profile: Profile | None
) -> MuseAccount:
    if reason := problem(_candidate(account, profile)):
        raise NotEligible(reason)
    if profile is None or profile.proxy_id is None:  # the rule above already refuses both
        raise NotEligible(GONE)
    proxy = proxies.get_proxy(db, profile.proxy_id)
    if proxy is None:
        raise NotEligible(f"Proxy của profile {profile.name} không còn")
    row = _row(db, account.id)
    state = row.state if row is not None else "none"
    cookies_at = row.cookies_at if row is not None else None
    return MuseAccount(
        gmail_id=account.id,
        email=account.email,
        profile_id=profile.id,
        profile_name=profile.name,
        proxy_url=proxies.proxy_url(proxy, cipher),
        state=state,
        state_label=states.state_label(state, cookies_at, row.state_message if row else ""),
        cookies_at=cookies_at,
        blocked_until=row.blocked_until if row is not None else None,
        block_kind=row.block_kind if row is not None else "",
        block_message=row.block_message if row is not None else "",
    )


def muse_account(db: Session, cipher: Cipher, gmail_id: int) -> MuseAccount:
    """The Gmail with its Muse state; `NotEligible(reason)` when it misses a condition."""
    account = gmail_service.get_account(db, gmail_id)
    if account is None:
        raise NotEligible(GONE)
    return _view(db, cipher, account, profiles.gmail_profiles(db, [gmail_id]).get(gmail_id))


@dataclass(frozen=True)
class Unusable:
    """A Gmail held by a profile that misses a Muse condition, with the reason (assumption 1)."""

    gmail_id: int
    email: str
    reason: str


def accounts_by_use(db: Session, cipher: Cipher) -> tuple[list[MuseAccount], list[Unusable]]:
    """Every Gmail held by a profile, split into usable for Muse and not (with the reason), each
    by email. Gmails outside any profile are left out: there can be many, and none can be used."""
    held = profiles.gmail_profiles(db)
    usable: list[MuseAccount] = []
    unusable: list[Unusable] = []
    for gmail_id, account in gmail_service.get_accounts(db, held).items():
        try:
            usable.append(_view(db, cipher, account, held[gmail_id]))
        except NotEligible as error:
            unusable.append(Unusable(account.id, account.email, str(error)))
    return sorted(usable, key=lambda item: item.email), sorted(unusable, key=lambda u: u.email)


def eligible_accounts(db: Session, cipher: Cipher) -> list[MuseAccount]:
    """Every Gmail that can be used for Muse, by email."""
    return accounts_by_use(db, cipher)[0]


def read_cookies(db: Session, cipher: Cipher, gmail_id: int) -> list[cookie_rules.Cookie]:
    row = _row(db, gmail_id)
    return cookie_rules.decrypt(cipher, row.cookies) if row is not None else []


@dataclass(frozen=True)
class CookieAudit:
    """A Gmail with a Muse row and the marks its stored cookies carry (antidetect-audit F0)."""

    gmail_id: int
    email: str
    state_label: str
    flags: cookie_rules.CookieFlags


def cookie_audit(db: Session, cipher: Cipher) -> list[CookieAudit]:
    """Every Gmail with a Muse row, by id, with the marks of its stored cookies. Names only: the
    values never leave this function, and no browser is touched."""
    rows = list(db.scalars(select(MuseAccountRow).order_by(MuseAccountRow.gmail_account_id)))
    accounts = gmail_service.get_accounts(db, [row.gmail_account_id for row in rows])
    return [
        CookieAudit(
            gmail_id=row.gmail_account_id,
            email=accounts[row.gmail_account_id].email,
            state_label=states.state_label(row.state, row.cookies_at, row.state_message),
            flags=cookie_rules.flags(cookie_rules.decrypt(cipher, row.cookies)),
        )
        for row in rows
        if row.gmail_account_id in accounts
    ]


# ----- writing -----


def _save(db: Session, gmail_id: int, **values: Any) -> None:
    row = _row(db, gmail_id)
    if row is None:
        row = MuseAccountRow(gmail_account_id=gmail_id)
        db.add(row)
    for key, value in values.items():
        setattr(row, key, value)
    db.commit()


def _save_live(app: FastAPI, gmail_id: int, cookies: list[cookie_rules.Cookie]) -> None:
    with app.state.sessionmaker() as db:
        _save(
            db,
            gmail_id,
            cookies=cookie_rules.encrypt(app.state.cipher, cookies),
            cookies_at=clock.now(),
            state="live",
            state_message="",
        )


def _save_failed(app: FastAPI, gmail_id: int, reason: str) -> None:
    with app.state.sessionmaker() as db:
        _save(db, gmail_id, state="login_failed", state_message=reason[:MAX_STATE_MESSAGE])


def mark_checkpoint(db: Session, gmail_id: int, reason: str) -> None:
    """D37: Meta holds this Gmail at a check a person must pass.

    The Gmail turns "Cần xác minh" (unless a person set it otherwise), so it leaves the picker, and
    its Muse state is `login_failed` with `reason`. Logs the Gmail's id only.
    """
    flagged = gmail_service.flag_verify(db, gmail_id)
    _save(db, gmail_id, state="login_failed", state_message=reason[:MAX_STATE_MESSAGE])
    logger.warning(
        "Meta holds the Muse account of Gmail %s; status set to verify: %s", gmail_id, flagged
    )


def _save_checkpoint(app: FastAPI, gmail_id: int, reason: str) -> None:
    with app.state.sessionmaker() as db:
        mark_checkpoint(db, gmail_id, reason)


def mark_expired(db: Session, gmail_id: int, reason: str) -> None:
    """Muse logged this Gmail out: the next `ensure_cookies` logs in again."""
    _save(db, gmail_id, state="expired", state_message=reason[:MAX_STATE_MESSAGE])


def set_blocked(db: Session, gmail_id: int, until: datetime, kind: str, message: str) -> None:
    """Out of quota until `until` (UTC); `kind` is "week" or "time". Ends by itself."""
    if kind not in BLOCK_KINDS:
        raise ValueError(f"block kind must be one of {BLOCK_KINDS}, not {kind!r}")
    _save(
        db,
        gmail_id,
        blocked_until=until,
        block_kind=kind,
        block_message=message[:MAX_BLOCK_MESSAGE],
    )


# ----- the browser -----


def _gmail_lock(gmail_id: int) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(gmail_id, threading.Lock())


def _stage(on_stage: StageFn | None, text: str) -> None:
    if on_stage is not None:
        on_stage(text)


def _wait_closed(runtime: BrowserRuntime, profile_id: int, timeout: float = CLOSE_TIMEOUT) -> None:
    """Until the profile's browser is gone (or failed), so the next job can open it again."""
    deadline = time.monotonic() + timeout
    while (state := runtime.status(profile_id)) is not None and state.state == "stopping":
        if time.monotonic() >= deadline:
            logger.warning("Browser of profile %s still closing after %s s", profile_id, timeout)
            return
        threading.Event().wait(0.1)


@contextlib.contextmanager
def _profile_open(app: FastAPI, profile_id: int) -> Iterator[BrowserRuntime]:
    """The profile's browser, running. Opened here (with no actor, so no automatic login hook)
    means closed here again, error or not; a browser that was already open stays open."""
    runtime = browser.runtime_of(app)
    _wait_closed(runtime, profile_id)  # a close of ours may still be finishing
    opened_here = browser.open_profile(app, profile_id, actor=None)
    try:
        runtime.wait_running(profile_id, timeout=OPEN_TIMEOUT)
        yield runtime
    finally:
        if opened_here:
            browser.close_profile(app, profile_id)
            _wait_closed(runtime, profile_id)


# ----- login -----


def _login_plan(db: Session, cipher: Cipher, account: MuseAccount) -> actions.LoginPlan:
    gmail = gmail_service.get_account(db, account.gmail_id)
    if gmail is None:
        raise NotEligible(GONE)
    return actions.LoginPlan(
        target=actions.Target(email=account.email, profile_name=account.profile_name),
        password=gmail_service.reveal(cipher, gmail).password,
        xpaths=get_xpaths(db, actions.LOGIN_CODES),
        timing=TIMING,
        stored_cookies=_stored_cookies(db, cipher, account.gmail_id),
        seed=tuple(gmail_service.untried_cookies(cipher, gmail)),  # D38: the pasted cookie
    )


def _stored_cookies(db: Session, cipher: Cipher, gmail_id: int) -> list[cookie_rules.Cookie]:
    """The Gmail's saved cookies to try before the password; unreadable ones count as none."""
    try:
        return read_cookies(db, cipher, gmail_id)
    except Exception:  # a changed key or damaged data: the password steps still work
        logger.info(
            "Saved Muse cookies of Gmail %s are unreadable; logging in by password", gmail_id
        )
        return []


def _failure_text(error: Exception) -> str:
    if isinstance(error, TimeoutError):
        return "Đăng nhập Muse quá thời gian chờ trình duyệt"
    return str(error) or type(error).__name__


def _record_seed(app: FastAPI, account: MuseAccount, plan: actions.LoginPlan) -> None:
    """D38: how the pasted cookie's one try went, on the Gmail. Never raises (it runs while a
    failed login's own error is on its way out)."""
    outcome = plan.seed_report.outcome
    if outcome is None:
        return
    try:
        with app.state.sessionmaker() as db:
            gmail_service.record_cookie_try(db, account.gmail_id, outcome == "used")
    except Exception as error:
        logger.warning(
            "Could not record the imported cookie of Gmail %s: %s",
            account.gmail_id,
            type(error).__name__,
        )
        return
    logger.info(
        "Muse login of Gmail %s on profile %s: imported cookie %s",
        account.gmail_id,
        account.profile_id,
        outcome,
    )


def _login_on(
    app: FastAPI,
    runtime: BrowserRuntime,
    account: MuseAccount,
    plan: actions.LoginPlan,
    on_stage: StageFn | None = None,
) -> list[Any]:
    """The login on a browser that is already running (the caller holds the Gmail lock); the
    pasted cookie's try is recorded whatever the outcome.

    antidetect-audit F3: the password steps wait for their turn (`pacing.gate`): one at a time
    across the app, starts SC_LOGIN_MIN_GAP_SECONDS apart. The wait is outside the action, so it
    never counts towards LOGIN_TIMEOUT.
    """
    profile_id = account.profile_id
    try:
        restore = partial(actions.restore, plan)
        cookies = runtime.submit_on(profile_id, restore, timeout=LOGIN_TIMEOUT).result()
        if cookies is not None:
            return cookies
        gap = app.state.settings.login_min_gap_seconds
        if pacing.gate.would_wait(gap):
            _stage(
                on_stage,
                f"Đang chờ lượt đăng nhập Muse cho {account.email} "
                f"(mỗi lần cách nhau {gap:g} giây)",
            )
        with pacing.gate.turn(account.gmail_id, gap) as waited:
            if waited:
                logger.info(
                    "Muse password login of Gmail %s waited %.0f s for its turn",
                    account.gmail_id,
                    waited,
                )
            password = partial(actions.password_login, plan, reload=waited > 1)
            return runtime.submit_on(profile_id, password, timeout=LOGIN_TIMEOUT).result()
    finally:
        _record_seed(app, account, plan)


def _log_in(
    app: FastAPI, account: MuseAccount, plan: actions.LoginPlan, on_stage: StageFn | None = None
) -> list[Any]:
    """Run the login on the profile's browser and record the outcome on the Gmail."""
    try:
        with _profile_open(app, account.profile_id) as runtime:
            cookies = _login_on(app, runtime, account, plan, on_stage)
    except Checkpoint as error:
        _save_checkpoint(app, account.gmail_id, str(error))
        raise
    except Exception as error:
        _save_failed(app, account.gmail_id, _failure_text(error))
        logger.warning(
            "Muse login of Gmail %s on profile %s failed: %s",
            account.gmail_id,
            account.profile_id,
            type(error).__name__,
        )
        raise
    _save_live(app, account.gmail_id, cookies)
    logger.info("Muse login of Gmail %s on profile %s: live", account.gmail_id, account.profile_id)
    return cookies


def ensure_cookies(
    app: FastAPI, gmail_id: int, on_stage: StageFn | None = None
) -> list[cookie_rules.Cookie]:
    """The Gmail's live Muse cookies, logging in first unless they are live already.

    Errors: NotEligible, LoginFailed, XPathNotFound, LaunchError; the quota block is not checked.
    """
    with _gmail_lock(gmail_id):
        with app.state.sessionmaker() as db:
            account = muse_account(db, app.state.cipher, gmail_id)
            if account.state == "live":
                return read_cookies(db, app.state.cipher, gmail_id)
            try:
                plan = _login_plan(db, app.state.cipher, account)
            except Exception as error:  # e.g. an XPath code missing from the store
                _save_failed(app, gmail_id, _failure_text(error))
                raise
        tries = " (thử cookie đi kèm)" if plan.seed else ""  # D38
        _stage(on_stage, f"Đang đăng nhập Muse bằng {account.email}{tries}")
        return _log_in(app, account, plan, on_stage)


# ----- logout and reset (functions for the automatic flow; nothing calls them in v1) -----


def _action_plan(db: Session, account: MuseAccount, codes: tuple[str, ...]) -> actions.ActionPlan:
    return actions.ActionPlan(
        target=actions.Target(email=account.email, profile_name=account.profile_name),
        xpaths=get_xpaths(db, codes),
        timing=TIMING,
    )


def _expire_if_live(app: FastAPI, gmail_id: int) -> None:
    """The browser is not logged in, so cookies recorded as live cannot be."""
    with app.state.sessionmaker() as db:
        row = _row(db, gmail_id)
        if row is not None and row.state == "live":
            mark_expired(db, gmail_id, "Trình duyệt của profile không còn đăng nhập Muse")


def _action_on(
    runtime: BrowserRuntime, app: FastAPI, account: MuseAccount, action: Callable[[Any], Any]
) -> Any:
    """An action on a browser that is already running (the caller holds the Gmail lock)."""
    try:
        return runtime.submit_on(account.profile_id, action, timeout=ACTION_TIMEOUT).result()
    except NotLoggedIn:
        _expire_if_live(app, account.gmail_id)
        raise


def _run_action(app: FastAPI, account: MuseAccount, action: Callable[[Any], Any]) -> Any:
    with _profile_open(app, account.profile_id) as runtime:
        return _action_on(runtime, app, account, action)


def _forget_cookies(app: FastAPI, gmail_id: int) -> None:
    with app.state.sessionmaker() as db:
        _save(db, gmail_id, cookies="", cookies_at=None, state="none", state_message="")


def logout(app: FastAPI, gmail_id: int, on_stage: StageFn | None = None) -> None:
    """Log the Gmail out of Muse on its profile's browser; its stored cookies are dropped.

    Only when that browser is logged in. Errors: NotEligible, NotLoggedIn, ActionFailed,
    XPathNotFound, LaunchError.
    """
    with _gmail_lock(gmail_id):
        with app.state.sessionmaker() as db:
            account = muse_account(db, app.state.cipher, gmail_id)
            plan = _action_plan(db, account, actions.LOGOUT_CODES)
        _stage(on_stage, f"Đang đăng xuất Muse của {account.email}")
        _run_action(app, account, partial(actions.logout, plan))
        _forget_cookies(app, gmail_id)
    logger.info("Muse logout of Gmail %s on profile %s: done", gmail_id, account.profile_id)


def reset_agent(app: FastAPI, gmail_id: int, on_stage: StageFn | None = None) -> str:
    """Reset the Gmail's Muse agent on its profile's browser; returns the agent's name.

    Only when that browser is logged in. Muse deletes the agent's data (no undo); the cookies stay.
    Errors: NotEligible, NotLoggedIn, ActionFailed, XPathNotFound, LaunchError.
    """
    with _gmail_lock(gmail_id):
        with app.state.sessionmaker() as db:
            account = muse_account(db, app.state.cipher, gmail_id)
            plan = _action_plan(db, account, actions.RESET_CODES)
        _stage(on_stage, f"Đang reset agent Muse của {account.email}")
        name = _run_action(app, account, partial(actions.reset, plan))
    logger.info("Muse agent reset of Gmail %s on profile %s: done", gmail_id, account.profile_id)
    return name


# ----- recovery: the steps of one kind of error, in one browser (SPEC-muse-recovery.md) -----


def _step_reset_agent(app: FastAPI, runtime: BrowserRuntime, account: MuseAccount) -> None:
    with app.state.sessionmaker() as db:
        plan = _action_plan(db, account, actions.RESET_CODES)
    _action_on(runtime, app, account, partial(actions.reset, plan))


def _step_logout(app: FastAPI, runtime: BrowserRuntime, account: MuseAccount) -> None:
    with app.state.sessionmaker() as db:
        plan = _action_plan(db, account, actions.LOGOUT_CODES)
    _action_on(runtime, app, account, partial(actions.logout, plan))
    _forget_cookies(app, account.gmail_id)


def _step_clear_browser_cookies(
    app: FastAPI, runtime: BrowserRuntime, account: MuseAccount
) -> None:
    _action_on(runtime, app, account, actions.clear_browser_cookies)
    _forget_cookies(app, account.gmail_id)


def _step_login(app: FastAPI, runtime: BrowserRuntime, account: MuseAccount) -> None:
    with app.state.sessionmaker() as db:
        plan = _login_plan(db, app.state.cipher, account)
    try:
        cookies = _login_on(app, runtime, account, plan)
    except Checkpoint as error:  # D37: a held Gmail turns "Cần xác minh" in the recovery too
        _save_checkpoint(app, account.gmail_id, str(error))
        raise
    _save_live(app, account.gmail_id, cookies)


STEP_RUNNERS: dict[str, Callable[[FastAPI, BrowserRuntime, MuseAccount], None]] = {
    "reset_agent": _step_reset_agent,
    "logout": _step_logout,
    "clear_browser_cookies": _step_clear_browser_cookies,
    "login": _step_login,
}


def recover(app: FastAPI, gmail_id: int, kind: str, on_stage: StageFn | None = None) -> None:
    """Mend the error `kind` of the Gmail: the steps of `recovery.RECOVERIES[kind]`, in order, on
    one open of the profile's browser and under one hold of the Gmail lock.

    Stops at the first step that fails: the Gmail is recorded as login_failed with the step's name
    and `RecoveryFailed(step, reason)` is raised. Errors before the browser: UnknownErrorKind,
    NotEligible, LaunchError. Calling it is the consent to the reset (Muse deletes the agent's
    data).
    """
    steps = recovery.steps_for(kind)  # an unknown kind fails before anything else
    with _gmail_lock(gmail_id):
        with app.state.sessionmaker() as db:
            account = muse_account(db, app.state.cipher, gmail_id)
        with _profile_open(app, account.profile_id) as runtime:
            for step in steps:
                label = recovery.STEPS[step]
                _stage(on_stage, f"Đang {label} Muse của {account.email}")
                try:
                    STEP_RUNNERS[step](app, runtime, account)
                except Exception as error:
                    reason = _failure_text(error)
                    failure = RecoveryFailed(step, reason, label)
                    _save_failed(app, gmail_id, str(failure))
                    logger.warning(
                        "Muse recovery %s of Gmail %s on profile %s failed at %s: %s",
                        kind,
                        gmail_id,
                        account.profile_id,
                        step,
                        type(error).__name__,
                    )
                    raise failure from error
    logger.info(
        "Muse recovery %s of Gmail %s on profile %s: done", kind, gmail_id, account.profile_id
    )


# ----- in the background -----

_running: set[int] = set()
_running_guard = threading.Lock()


def start_login(app: FastAPI, gmail_id: int) -> bool:
    """`ensure_cookies` in its own thread; False when this Gmail is already logging in that way.

    For the chat's Gmail picker: the outcome lands in the Gmail's state (live, or login_failed with
    the reason). Never raises.
    """
    with _running_guard:
        if gmail_id in _running:
            return False
        _running.add(gmail_id)

    def run() -> None:
        try:
            ensure_cookies(app, gmail_id)
        except Exception as error:  # recorded on the Gmail by ensure_cookies (but NotEligible)
            logger.warning(
                "Background Muse login of Gmail %s failed: %s", gmail_id, type(error).__name__
            )
        finally:
            with _running_guard:
                _running.discard(gmail_id)

    threading.Thread(target=run, name=f"muse-login-{gmail_id}", daemon=True).start()
    return True


def login_running(gmail_id: int) -> bool:
    with _running_guard:
        return gmail_id in _running


def login_waiting(gmail_id: int) -> bool:
    """Whether a password login of this Gmail waits for its turn (antidetect-audit F3)."""
    return pacing.gate.waiting(gmail_id)


# ----- after a person opens a profile (browser_runtime._start_login) -----


def _gmail_of_profile(db: Session, cipher: Cipher, profile_id: int) -> MuseAccount | None:
    """The profile's Muse Gmail; None when the profile holds no Gmail at all."""
    profile = profiles.get_profile(db, profile_id)
    ids = profiles.profile_gmail_ids(profile) if profile is not None else []
    if not ids:
        return None
    return muse_account(db, cipher, ids[0])  # NotEligible for two Gmail, no proxy...


def _refresh(app: FastAPI, account: MuseAccount) -> None:
    """On the browser the person opened: export fresh cookies, logging in first if needed."""
    with _gmail_lock(account.gmail_id):
        with app.state.sessionmaker() as db:
            plan = _login_plan(db, app.state.cipher, account)
        runtime = browser.runtime_of(app)
        runtime.wait_running(account.profile_id, timeout=OPEN_TIMEOUT)
        try:
            cookies = _login_on(app, runtime, account, plan)
        except Checkpoint as error:
            _save_checkpoint(app, account.gmail_id, str(error))
            raise
        except LoginFailed as error:
            _save_failed(app, account.gmail_id, str(error))
            raise
        _save_live(app, account.gmail_id, cookies)


def _held_gmail_of_profile(db: Session, profile_id: int) -> int | None:
    """D37: the profile's Gmail when it waits for a person ("Cần xác minh"), else None."""
    profile = profiles.get_profile(db, profile_id)
    ids = profiles.profile_gmail_ids(profile) if profile is not None else []
    if len(ids) != 1:
        return None
    account = gmail_service.get_account(db, ids[0])
    return account.id if account is not None and account.status == "verify" else None


def _show_muse(app: FastAPI, profile_id: int) -> None:
    """D37: muse.ai in the person's tab, so they see Meta's check at once; nothing is filled."""
    runtime = browser.runtime_of(app)
    runtime.wait_running(profile_id, timeout=OPEN_TIMEOUT)
    action = partial(actions.open_home, actions.MUSE_URL)
    runtime.submit_on(profile_id, action, timeout=ACTION_TIMEOUT).result()


def run_after_open(app: FastAPI, profile_id: int) -> None:
    """The hook `browser_runtime` runs after a person opened a profile. Never raises; logs the
    profile id and what happened only (no email, password or cookie)."""
    try:
        with app.state.sessionmaker() as db:
            held = _held_gmail_of_profile(db, profile_id)
            account = None if held else _gmail_of_profile(db, app.state.cipher, profile_id)
        if held:
            _show_muse(app, profile_id)
            logger.info("Profile %s: its Gmail waits for a person; muse.ai shown", profile_id)
            return
        if account is None:
            return
        _refresh(app, account)
    except NotEligible:
        logger.info("Muse login after opening profile %s skipped: not usable for Muse", profile_id)
    except Exception as error:
        logger.warning(
            "Muse login after opening profile %s failed: %s", profile_id, type(error).__name__
        )
    else:
        logger.info("Muse login after opening profile %s: live", profile_id)
