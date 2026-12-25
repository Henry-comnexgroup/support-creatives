"""The steps on muse.ai, run as `submit_on` actions on the profile's browser loop.

Only awaits in here (docs/browser-modules.md): the service reads the database and the XPath values
first and hands them over in a plan. Errors name the XPath *code*, never its value, so an admin can
fix the value in the store without touching code. Nothing here logs.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from app.modules.muse_login import cookies as cookie_rules
from app.modules.muse_login.errors import LoginFailed, MuseError, NotLoggedIn

MUSE_URL = "https://muse.ai"
SESSION_PATH = "/api/session?vm_state=live"
LOGIN_CODES = (
    "input.input",
    "login.button_continue",
    "login.use_password",
    "input.password",
    "login.password_confirm",
    "login.error_login",
)

# Asked from inside the tab, so the request goes through the browser's proxy with its cookies.
# Playwright's own `context.request` would not: it cannot use a SOCKS5 proxy with a password.
_FETCH_STATUS = """async (path) => {
    const response = await fetch(path, {credentials: "include", cache: "no-store"});
    return response.status;
}"""


@dataclass(frozen=True)
class Timing:
    """Seconds. Tests pass short ones."""

    step: float = 10  # one element to show up, or a button to become enabled
    check: float = 15  # the check after the last click
    login: float = 60  # the session to turn 200 after the password
    poll: float = 0.5


@dataclass(frozen=True)
class Target:
    """Whose browser this is, for the messages."""

    email: str
    profile_name: str


@dataclass(frozen=True)
class LoginPlan:
    target: Target
    password: str = field(repr=False)
    xpaths: dict[str, str] = field(repr=False)
    base_url: str = MUSE_URL
    timing: Timing = Timing()


def _locator(page: Any, xpaths: dict[str, str], code: str) -> Any:
    return page.locator("xpath=" + xpaths[code])


async def visible(
    page: Any,
    xpaths: dict[str, str],
    code: str,
    timing: Timing,
    fail: Callable[[str], MuseError],
    *,
    pick: str = "first",
) -> Any:
    """The first (or last) element of `code` once it shows, or `fail("Không thấy <code> ...")`."""
    locator = getattr(_locator(page, xpaths, code), pick)
    try:
        await locator.wait_for(state="visible", timeout=timing.step * 1000)
    except PlaywrightTimeout:
        raise fail(f"Không thấy {code} sau {timing.step:g} giây") from None
    return locator


async def _status(page: Any) -> int | None:
    """The status of /api/session, or None while the tab is between two pages."""
    try:
        return int(await page.evaluate(_FETCH_STATUS, SESSION_PATH))
    except PlaywrightError:
        return None


async def session_status(page: Any, timing: Timing, fail: Callable[[str], MuseError]) -> int:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timing.step
    while (status := await _status(page)) is None:
        if loop.time() >= deadline:
            raise fail(f"Không hỏi được trạng thái đăng nhập Muse sau {timing.step:g} giây")
        await asyncio.sleep(timing.poll)
    return status


async def require_session(page: Any, target: Target, timing: Timing, fail: Callable) -> None:
    """Logout and reset run only on a browser that is logged in to Muse."""
    if await session_status(page, timing, fail) != 200:
        raise NotLoggedIn(f"{target.email} chưa đăng nhập Muse trên profile {target.profile_name}")


# ----- login -----


async def _fill(page: Any, plan: LoginPlan) -> None:
    """The user's steps (app/modules/login, 2026-12-25), for the Gmail asked for."""
    xpaths, timing = plan.xpaths, plan.timing
    await (await visible(page, xpaths, "input.input", timing, LoginFailed)).fill(plan.target.email)
    await (await visible(page, xpaths, "login.button_continue", timing, LoginFailed)).click()
    await (await visible(page, xpaths, "login.use_password", timing, LoginFailed)).click()
    await (await visible(page, xpaths, "input.password", timing, LoginFailed)).fill(plan.password)
    await (await visible(page, xpaths, "login.password_confirm", timing, LoginFailed)).click()


async def _wait_logged_in(page: Any, plan: LoginPlan) -> None:
    """Until the session turns 200; the page's error message ends the wait at once."""
    timing = plan.timing
    error = _locator(page, plan.xpaths, "login.error_login").first
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timing.login
    while True:
        if await error.is_visible():
            text = (await error.inner_text()).strip()
            raise LoginFailed(text or "Muse báo lỗi đăng nhập")
        if await _status(page) == 200:
            return
        if loop.time() >= deadline:
            raise LoginFailed(f"Đăng nhập Muse chưa xong sau {timing.login:g} giây")
        await asyncio.sleep(timing.poll)


async def login(plan: LoginPlan, context: Any) -> list[cookie_rules.Cookie]:
    """Log in (unless the browser already is) and return the cookies to keep."""
    page = context.pages[-1] if context.pages else await context.new_page()
    await page.goto(plan.base_url)
    if await session_status(page, plan.timing, LoginFailed) != 200:
        await _fill(page, plan)
        await _wait_logged_in(page, plan)
    try:
        return cookie_rules.export(await context.cookies())
    except cookie_rules.CookieError as error:
        raise LoginFailed(str(error)) from None
