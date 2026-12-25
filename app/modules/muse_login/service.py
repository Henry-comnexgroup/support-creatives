"""muse-login: the Muse session of each Gmail, on its own profile's browser (SPEC-muse-login).

Every call blocks (it waits for the browser): call it from a background thread, never from the
browser loop. One job at a time per Gmail: login, logout and reset share a lock. The database and
the XPath values are read before the browser is touched; cookies, passwords and proxy strings are
never logged.
"""

import contextlib
import logging
import random
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from functools import partial
from typing import Any

from fastapi import FastAPI
from playwright.async_api import TimeoutError as PlaywrightTimeout
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.crypto import Cipher
from app.modules.browser_runtime import service as browser
from app.modules.browser_runtime.runtime import BrowserRuntime
from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity import clock
from app.modules.muse_login import actions, states
from app.modules.muse_login import cookies as cookie_rules
from app.modules.muse_login.eligibility import Candidate, problem
from app.modules.muse_login.errors import ActionFailed as ActionFailed
from app.modules.muse_login.errors import LoginFailed as LoginFailed
from app.modules.muse_login.errors import NotEligible as NotEligible
from app.modules.muse_login.errors import NotLoggedIn as NotLoggedIn
from app.modules.muse_login.models import (
    BLOCK_KINDS,
    MAX_BLOCK_MESSAGE,
    MAX_STATE_MESSAGE,
    MuseAccountRow,
)
from app.modules.profiles import service as profiles
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.proxies import service as proxies
from app.modules.xpaths.service import get_xpath, get_xpaths

logger = logging.getLogger(__name__)

StageFn = Callable[[str], None]
OPEN_TIMEOUT = 90  # seconds for the browser to be running
CLOSE_TIMEOUT = 30  # seconds for a browser this module opened to be gone again
LOGIN_TIMEOUT = 150  # seconds for the login action, queueing behind other actions included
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


def eligible_accounts(db: Session, cipher: Cipher) -> list[MuseAccount]:
    """Every Gmail that can be used for Muse, by email."""
    held = profiles.gmail_profiles(db)
    found: list[MuseAccount] = []
    for gmail_id, account in gmail_service.get_accounts(db, held).items():
        with contextlib.suppress(NotEligible):
            found.append(_view(db, cipher, account, held[gmail_id]))
    return sorted(found, key=lambda item: item.email)


def read_cookies(db: Session, cipher: Cipher, gmail_id: int) -> list[cookie_rules.Cookie]:
    row = _row(db, gmail_id)
    return cookie_rules.decrypt(cipher, row.cookies) if row is not None else []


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
    )


def _failure_text(error: Exception) -> str:
    if isinstance(error, TimeoutError):
        return "Đăng nhập Muse quá thời gian chờ trình duyệt"
    return str(error) or type(error).__name__


def _log_in(app: FastAPI, account: MuseAccount, plan: actions.LoginPlan) -> list[Any]:
    """Run the login on the profile's browser and record the outcome on the Gmail."""
    try:
        with _profile_open(app, account.profile_id) as runtime:
            action = partial(actions.login, plan)
            cookies = runtime.submit_on(account.profile_id, action, timeout=LOGIN_TIMEOUT).result()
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
        _stage(on_stage, f"Đang đăng nhập Muse bằng {account.email}")
        return _log_in(app, account, plan)


# ----- the first version (2026-12-25), still started by `browser_runtime._start_login` -----

LOGIN_URL = "https://muse.ai/"


def active_gmails_of_profile(db: Session, profile_id: int) -> list[GmailAccount]:
    stmt = (
        select(GmailAccount)
        .join(ProfileGmailAccount, ProfileGmailAccount.gmail_account_id == GmailAccount.id)
        .where(
            ProfileGmailAccount.profile_id == profile_id,
            GmailAccount.status == "active",
        )
        .order_by(GmailAccount.id)
    )
    return list(db.scalars(stmt))


def main(app: FastAPI, profile_id: int, url: str = LOGIN_URL) -> tuple[bool, str]:
    """Log a random active Gmail of the profile in. The browser must be opening or running."""
    # 1. Đọc dữ liệu (DB, XPath) TRƯỚC, ngoài luồng trình duyệt
    with app.state.sessionmaker() as db:
        input_email = get_xpath(db, "input.input")
        button_continue = get_xpath(db, "login.button_continue")
        use_password = get_xpath(db, "login.use_password")
        input_password = get_xpath(db, "input.password")
        password_confirm = get_xpath(db, "login.password_confirm")
        error_login = get_xpath(db, "login.error_login")
        accounts = active_gmails_of_profile(db, profile_id)
        if not accounts:
            raise ValueError("Profile chưa có Gmail đang dùng")
        # chọn một lần: email và mật khẩu cùng một tài khoản (không dùng cho bảo mật)
        account = random.choice(accounts)  # noqa: S311
        email = account.email
        password = gmail_service.reveal(app.state.cipher, account).password

    # 2. Chờ "Đang chạy" (chặn luồng này, không phải luồng của runtime)
    runtime = browser.runtime_of(app)
    runtime.wait_running(profile_id, timeout=90)

    # 3. Việc trên trình duyệt: chỉ dùng await của Playwright
    async def action(context: Any) -> tuple[bool, str]:
        page = context.pages[-1] if context.pages else await context.new_page()
        await page.goto(url)

        # Gắn gmail
        await page.locator("xpath=" + input_email).fill(email)
        await page.locator("xpath=" + button_continue).click()

        # Gắn password
        xpath_use_password = page.locator("xpath=" + use_password)
        # chờ tối đa 5 giây, trả về ngay khi phần tử hiện
        await xpath_use_password.wait_for(timeout=5000)
        await xpath_use_password.click()

        await page.locator("xpath=" + input_password).fill(password)
        xpath_password_confirm = page.locator("xpath=" + password_confirm)
        # chờ tối đa 5 giây, trả về ngay khi phần tử hiện
        await xpath_password_confirm.wait_for(timeout=5000)
        await xpath_password_confirm.click()

        # Kiểm tra đăng nhập: chờ thông báo lỗi một lúc, không thấy thì coi là thành công
        loi = page.locator("xpath=" + error_login)
        try:
            await loi.first.wait_for(state="visible", timeout=5000)
        except PlaywrightTimeout:
            return True, "Đăng nhập thành công"
        return False, (await loi.first.inner_text()).strip()

    return runtime.submit_on(profile_id, action, timeout=60).result()


def run_after_open(app: FastAPI, profile_id: int) -> None:
    """Entry point of the thread `open_profile` starts. Never raises; never logs the login."""
    try:
        ok, message = main(app, profile_id)
    except ValueError as error:  # chưa có Gmail đang dùng: việc bình thường, không phải lỗi
        logger.warning("Login of profile %s skipped: %s", profile_id, error)
    except Exception:
        logger.exception("Login of profile %s failed", profile_id)
    else:
        log = logger.info if ok else logger.warning
        log("Login of profile %s: %s", profile_id, message)
