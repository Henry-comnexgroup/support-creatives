"""The steps on muse.ai, run as `submit_on` actions on the profile's browser loop.

Only awaits in here (docs/browser-modules.md): the service reads the database and the XPath values
first and hands them over in a plan. Errors name the XPath *code*, never its value, so an admin can
fix the value in the store without touching code. Nothing here logs.
"""

import asyncio
import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

from app.modules.muse_login import cookies as cookie_rules
from app.modules.muse_login.errors import (
    ActionFailed,
    Checkpoint,
    LoginFailed,
    MuseError,
    NotLoggedIn,
)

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
# settings.settings (the dock's ≡ button) only opens a menu; its "Settings" item opens the dialog
SETTINGS_CODES = ("settings.settings", "settings.menu_settings")
LOGOUT_CODES = (*SETTINGS_CODES, "logout.logout")
RESET_CODES = (
    *SETTINGS_CODES,
    "settings.data_controls",
    "settings.reset_muse",
    "settings.input_agent_name",
    "settings.button_reset",
)
RESET_WORD = "Reset"

# Meta holds an account here (D37): auth.meta.com/checkpoints/… is "Confirm you're human"; any other
# auth.meta.com page is the emailed code or the account chooser. A held session still answers 200,
# with {"status": "unavailable"} where a usable one says "assigned".
AUTH_HOST = "auth.meta.com"
CHECKPOINT_PATH = "/checkpoints/"
UNAVAILABLE = "unavailable"

# Asked from inside the tab, so the request goes through the browser's proxy with its cookies.
# Playwright's own `context.request` would not: it cannot use a SOCKS5 proxy with a password.
# Also reads the JSON's "status" (D37); a body that is not JSON gives null, the old behaviour.
_FETCH_SESSION = """async (path) => {
    const response = await fetch(path, {credentials: "include", cache: "no-store"});
    let body = null;
    try {
        const data = await response.clone().json();
        if (data && typeof data.status === "string") body = data.status;
    } catch (error) {}
    return {status: response.status, body: body};
}"""


@dataclass(frozen=True)
class Timing:
    """Seconds. Tests pass short ones."""

    step: float = 10  # one element to show up, or a button to become enabled
    check: float = 15  # the check after the last click
    login: float = 60  # the session to turn 200 after the password
    held: float = 20  # D37: this long on auth.meta.com (not /checkpoints/) after it = held
    poll: float = 0.5


@dataclass(frozen=True)
class Target:
    """Whose browser this is, for the messages."""

    email: str
    profile_name: str


@dataclass
class SeedReport:
    """How the cookie pasted with the Gmail (D38) did in this login: "used", "dead", or None when
    it was not tried (none, already logged in, the saved cookies worked, or no answer). The action
    writes it; the service reads it once the action is over, also when the action failed."""

    outcome: str | None = None


@dataclass(frozen=True)
class LoginPlan:
    target: Target
    password: str = field(repr=False)
    xpaths: dict[str, str] = field(repr=False)
    base_url: str = MUSE_URL
    timing: Timing = Timing()
    stored_cookies: list[cookie_rules.Cookie] = field(default_factory=list, repr=False)
    seed: tuple[cookie_rules.Cookie, ...] = field(default=(), repr=False)  # D38, when untried
    seed_report: SeedReport = field(default_factory=SeedReport, repr=False, compare=False)


@dataclass(frozen=True)
class ActionPlan:
    """A logout or a reset."""

    target: Target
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


def held_reason(url: str) -> str | None:
    """ "checkpoint" or "code" when the tab is on Meta's auth pages (D37), else None."""
    parts = urlsplit(url or "")
    if (parts.hostname or "").lower() != AUTH_HOST:
        return None
    return "checkpoint" if parts.path.startswith(CHECKPOINT_PATH) else "code"


async def _session(page: Any) -> tuple[int | None, str | None]:
    """(HTTP status, the JSON's "status") of /api/session; (None, None) while between two pages."""
    try:
        result = await page.evaluate(_FETCH_SESSION, SESSION_PATH)
    except PlaywrightError:
        return None, None
    body = result.get("body")
    return int(result["status"]), body if isinstance(body, str) else None


async def _status(page: Any) -> int | None:
    """The status of /api/session, or None while the tab is between two pages."""
    return (await _session(page))[0]


def _usable(status: int | None, body: str | None) -> bool:
    """A Muse session that can work: 200, and not the "unavailable" of an account Meta holds."""
    return status == 200 and body != UNAVAILABLE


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


class StepMissing(LoginFailed):
    """A step of the login form did not show in time (D40: the error says where the tab stood)."""


async def _tab_note(page: Any) -> str:
    """D40 (N6): " (tab ở <host><path> · «<title>»)" for a login error saying a wait ran out.

    Host and path only: a query or a fragment can hold a token. The title is cut at 60
    characters. A tab that cannot be read adds nothing (bench 2026-12-26, Gmail #22 and #26: the
    error said only "chưa xong sau 60 giây", so a captcha, a code page, a wrong password and a slow
    proxy all read the same).
    """
    parts = urlsplit(page.url or "")
    if not parts.hostname:
        return ""
    try:
        title = (await page.title()).strip()
    except PlaywrightError:
        return ""
    shown = f" · «{title[:60]}»" if title else ""
    return f" (tab ở {parts.hostname}{parts.path or '/'}{shown})"


async def _fill(page: Any, plan: LoginPlan) -> None:
    """The user's steps (app/modules/login, 2026-12-25), for the Gmail asked for.

    D37: a step that does not show while the tab sits on Meta's auth pages is a `Checkpoint`, not
    a missing element (bench, Gmail #8: muse.ai moved the tab there while the form was awaited).
    """
    try:
        await _fill_steps(page, plan)
    except LoginFailed as error:
        if reason := held_reason(page.url):
            raise Checkpoint(reason) from None
        if isinstance(error, StepMissing):  # D40 (N6): say where the tab stood
            raise StepMissing(str(error) + await _tab_note(page)) from None
        raise


async def _fill_steps(page: Any, plan: LoginPlan) -> None:
    xpaths, timing = plan.xpaths, plan.timing
    await (await visible(page, xpaths, "input.input", timing, StepMissing)).fill(plan.target.email)
    await (await visible(page, xpaths, "login.button_continue", timing, StepMissing)).click()
    await (await visible(page, xpaths, "login.use_password", timing, StepMissing)).click()
    await (await visible(page, xpaths, "input.password", timing, StepMissing)).fill(plan.password)
    await (await visible(page, xpaths, "login.password_confirm", timing, StepMissing)).click()


async def _error_text(error: Any) -> str | None:
    """The login error the page shows, or None (also while the tab is between two pages)."""
    try:
        if await error.is_visible():
            return (await error.inner_text()).strip() or "Muse báo lỗi đăng nhập"
    except PlaywrightError:
        return None
    return None


async def _wait_logged_in(page: Any, plan: LoginPlan) -> None:
    """Until the session can work; the page's error message ends the wait at once.

    D37: a held account ends it too, with `Checkpoint`. /checkpoints/ counts at once; another
    auth.meta.com page only after `timing.held`, as the login itself may pass through one.
    """
    timing = plan.timing
    error = _locator(page, plan.xpaths, "login.error_login").first
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timing.login
    on_auth_since: float | None = None
    while True:
        if (text := await _error_text(error)) is not None:
            raise LoginFailed(text)
        reason = held_reason(page.url)
        if reason == "checkpoint":
            raise Checkpoint(reason)
        if reason is None:
            on_auth_since = None
            if _usable(*await _session(page)):  # the fetch would go to auth.meta.com otherwise
                return
        else:
            on_auth_since = loop.time() if on_auth_since is None else on_auth_since
            if loop.time() - on_auth_since >= timing.held:
                raise Checkpoint(reason)
        if loop.time() >= deadline:
            note = await _tab_note(page)  # D40 (N6)
            raise LoginFailed(f"Đăng nhập Muse chưa xong sau {timing.login:g} giây{note}")
        await asyncio.sleep(timing.poll)


async def _already_in(page: Any, timing: Timing) -> bool:
    """Whether the browser is logged in already (False: the form is needed).

    D37: a session Meta holds answers 200 with "unavailable", and muse.ai sends the tab to
    auth.meta.com: that is a `Checkpoint`, and the form is not filled again (it would only have Meta
    send another code).
    """
    loop = asyncio.get_running_loop()
    start = loop.time()
    held = False  # "unavailable" seen: how a session Meta holds answers (bench, 2026-12-26)
    while True:
        status, body = await _session(page)
        # asked after the fetch: the tab may have gone to auth.meta.com meanwhile, where the same
        # fetch answers 404 (bench, Gmail #8, 2026-12-26)
        if reason := held_reason(page.url):
            raise Checkpoint(reason)
        held = held or body == UNAVAILABLE
        # a held session then answers 401 on muse.ai before the tab goes to auth.meta.com some
        # seconds later: that 401 is no reason to fill the form, so wait as long as for a held page
        if status is not None and status != 200 and not held:
            return False
        if _usable(status, body):
            return True
        limit = timing.held if held else timing.step
        if loop.time() - start >= limit:
            if status is None:
                raise LoginFailed(f"Không hỏi được trạng thái đăng nhập Muse sau {limit:g} giây")
            raise LoginFailed(
                f"Muse báo phiên của Gmail này chưa dùng được ({UNAVAILABLE}) sau "
                f"{limit:g} giây; thử lại sau."
            )
        await asyncio.sleep(timing.poll)


async def _try_stored(page: Any, plan: LoginPlan, context: Any) -> bool:
    """Load the Gmail's saved cookies and see whether muse.ai takes them as a login. A browser that
    refuses them counts as "no": the password steps are still there."""
    usable = cookie_rules.keep(plan.stored_cookies)
    if not usable:
        return False
    try:
        await context.add_cookies(usable)
        await page.goto(plan.base_url)
    except PlaywrightError:
        return False
    return await _session_works(page, plan.timing)  # D37: 200 alone is not a login


def _where(cookie: cookie_rules.Cookie) -> tuple[str, str]:
    """(domain, path) of a cookie once in the browser: a url cookie lives on its host, at /."""
    if url := cookie.get("url"):
        return urlsplit(str(url)).hostname or "", "/"
    return str(cookie.get("domain", "")), str(cookie.get("path") or "/")


async def _take_out(context: Any, cookies: list[cookie_rules.Cookie]) -> None:
    """Remove exactly these cookies again (by name, domain and path), nothing else."""
    for cookie in cookies:
        domain, path = _where(cookie)
        with contextlib.suppress(PlaywrightError):
            await context.clear_cookies(name=cookie["name"], domain=domain, path=path)


async def _try_seed(page: Any, plan: LoginPlan, context: Any) -> bool:
    """D38: the cookie pasted with the Gmail, its one try. Taken by muse.ai: "used". Refused by the
    browser or not 200: "dead", and taken out again so the password steps meet the usual page."""
    if not plan.seed:
        return False
    usable = cookie_rules.keep(list(plan.seed))
    if not usable:
        plan.seed_report.outcome = "dead"
        return False
    works = False
    try:
        await context.add_cookies(usable)
        await page.goto(plan.base_url)
    except PlaywrightError:
        pass  # a cookie the browser refuses never works
    else:
        try:  # D37's rule; no answer still raises LoginFailed: still untried
            works = await _session_works(page, plan.timing)
        except Checkpoint:  # Meta took the cookie: it is the account Meta holds, not the cookie
            plan.seed_report.outcome = "used"
            raise
    if works:
        plan.seed_report.outcome = "used"
        return True
    plan.seed_report.outcome = "dead"
    await _take_out(context, usable)
    await page.goto(plan.base_url)
    return False


async def _session_works(page: Any, timing: Timing) -> bool:
    """D37's rule for D38's cookie tries, after the goto: True only for a session that can work.
    Meta's auth pages are a `Checkpoint`; a refused or "unavailable" session is False, so the next
    try or the password steps go on; no answer at all is a `LoginFailed`, as before."""
    loop = asyncio.get_running_loop()
    start = loop.time()
    held = False  # "unavailable" seen: then a 401 on muse.ai comes before the redirect
    while True:
        status, body = await _session(page)
        if reason := held_reason(page.url):  # after the fetch: the tab may have moved meanwhile
            raise Checkpoint(reason)
        held = held or body == UNAVAILABLE
        if status is not None and status != 200 and not held:
            return False
        if _usable(status, body):
            return True
        limit = timing.held if held else timing.step  # Meta redirects late
        if loop.time() - start >= limit:
            if status is None:
                raise LoginFailed(f"Không hỏi được trạng thái đăng nhập Muse sau {limit:g} giây")
            return False
        await asyncio.sleep(timing.poll)


async def login(plan: LoginPlan, context: Any) -> list[cookie_rules.Cookie]:
    """Log in and return the cookies to keep: the browser's own session first, then the Gmail's
    saved cookies, then the cookie pasted with it (D38, once), then the password steps."""
    page = context.pages[-1] if context.pages else await context.new_page()
    await page.goto(plan.base_url)
    logged_in = await _already_in(page, plan.timing)  # D37: a held session is a Checkpoint here
    if not logged_in:
        logged_in = await _try_stored(page, plan, context) or await _try_seed(page, plan, context)
    if not logged_in:
        await _fill(page, plan)
        await _wait_logged_in(page, plan)
    try:
        return cookie_rules.export(await context.cookies())
    except cookie_rules.CookieError as error:
        raise LoginFailed(str(error)) from None


async def open_home(base_url: str, context: Any) -> None:
    """D37: show muse.ai in the person's tab, filling nothing (a Gmail Meta holds)."""
    page = context.pages[-1] if context.pages else await context.new_page()
    await page.goto(base_url)


# ----- the Settings dialog (logout and reset) -----


async def _open_settings(page: Any, xpaths: dict[str, str], timing: Timing) -> None:
    """The dock's ≡ button, then the "Settings" item of the menu it opens (muse.ai, 2026-12-25)."""
    for code in SETTINGS_CODES:
        await (await visible(page, xpaths, code, timing, ActionFailed)).click()


# ----- logout -----


async def _session_ended(page: Any, timing: Timing) -> bool:
    """Whether /api/session stops answering 200 within `timing.check`."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timing.check
    while True:
        status = await _status(page)
        if status is not None and status != 200:
            return True
        if loop.time() >= deadline:
            return False
        await asyncio.sleep(timing.poll)


async def logout(plan: ActionPlan, context: Any) -> None:
    """Settings, then Log out (the user's steps, 2026-12-25), in a tab of its own."""
    xpaths, timing = plan.xpaths, plan.timing
    page = await context.new_page()  # leaves the person's own tab alone
    try:
        await page.goto(plan.base_url)
        await require_session(page, plan.target, timing, ActionFailed)
        await _open_settings(page, xpaths, timing)
        await (await visible(page, xpaths, "logout.logout", timing, ActionFailed)).click()
        if not await _session_ended(page, timing):
            raise ActionFailed(f"Đã bấm Log out nhưng Muse vẫn đăng nhập sau {timing.check:g} giây")
    finally:
        await page.close()


# ----- reset -----


def agent_name_from(text: str) -> str:
    """ "Reset Muse" -> "Muse": the element's first line without the word "Reset" in front."""
    line = next((part.strip() for part in text.splitlines() if part.strip()), "")
    if line.startswith(RESET_WORD) and (name := line[len(RESET_WORD) :].strip()):
        return name
    raise ActionFailed(f'Không đọc được tên agent từ "{text.strip()}"')


async def _enabled_within(button: Any, timing: Timing) -> bool:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timing.step
    while not await button.is_enabled():
        if loop.time() >= deadline:
            return False
        await asyncio.sleep(timing.poll)
    return True


async def _gone(page: Any, xpaths: dict[str, str], code: str, timing: Timing) -> bool:
    try:
        await _locator(page, xpaths, code).first.wait_for(
            state="hidden", timeout=timing.check * 1000
        )
    except PlaywrightTimeout:
        return False
    return True


async def reset(plan: ActionPlan, context: Any) -> str:
    """Settings, Data controls, "Reset <agent>", type the agent's name, Reset (the user's steps,
    2026-12-25), in a tab of its own. Returns the agent's name."""
    xpaths, timing = plan.xpaths, plan.timing
    page = await context.new_page()
    try:
        await page.goto(plan.base_url)
        await require_session(page, plan.target, timing, ActionFailed)
        await _open_settings(page, xpaths, timing)
        await (await visible(page, xpaths, "settings.data_controls", timing, ActionFailed)).click()
        row = await visible(page, xpaths, "settings.reset_muse", timing, ActionFailed)
        name = agent_name_from(await row.inner_text())
        await row.click()
        name_input = await visible(page, xpaths, "settings.input_agent_name", timing, ActionFailed)
        await name_input.fill(name)
        # the code may also match the "Reset <agent>" button behind the dialog: the dialog's is last
        button = await visible(
            page, xpaths, "settings.button_reset", timing, ActionFailed, pick="last"
        )
        if not await _enabled_within(button, timing):
            raise ActionFailed(
                f"Nút Reset vẫn bị khóa sau {timing.step:g} giây; "
                f'tên agent "{name}" có thể không khớp'
            )
        await button.click()
        if not await _gone(page, xpaths, "settings.input_agent_name", timing):
            raise ActionFailed(
                f"Đã bấm Reset nhưng hộp xác nhận chưa đóng sau {timing.check:g} giây"
            )
        return name
    finally:
        await page.close()


# ----- the browser's cookies -----


async def clear_browser_cookies(context: Any) -> None:
    """Every cookie of the profile browser context (Google's too: the next login is by password)."""
    await context.clear_cookies()
