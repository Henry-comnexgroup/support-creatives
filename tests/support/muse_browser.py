"""A scripted muse.ai for muse-login tests: no DOM, no network.

Plug it in with `FakeLauncher(context_factory=site.context)`, or hand `site.context()` straight to
an action. Elements are keyed by their XPath value; `xpaths()` gives each code the value "//<code>"
so a test reads in codes. The shared `FakeContext` of tests/support/browser.py stays as it is.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

LOGIN_CODES = (
    "input.input",
    "login.button_continue",
    "login.use_password",
    "input.password",
    "login.password_confirm",
    "login.error_login",
)
LOGOUT_CODES = ("settings.settings", "settings.menu_settings", "logout.logout")
RESET_CODES = (
    "settings.settings",
    "settings.menu_settings",
    "settings.data_controls",
    "settings.reset_muse",
    "settings.input_agent_name",
    "settings.button_reset",
)


def value_of(code: str) -> str:
    return f"//{code}"


def xpaths(codes: tuple[str, ...] = LOGIN_CODES + LOGOUT_CODES + RESET_CODES) -> dict[str, str]:
    return {code: value_of(code) for code in codes}


def cookie(name: str, domain: str = "muse.ai") -> dict[str, Any]:
    return {
        "name": name,
        "value": f"value-of-{name}",
        "domain": domain,
        "path": "/",
        "expires": 1893456000,
        "httpOnly": True,
        "secure": True,
        "sameSite": "Lax",
    }


@dataclass
class Element:
    text: str = ""
    visible: bool = True
    disabled_checks: int = 0  # is_enabled() answers False this many times; -1: always


class MuseSite:
    """One fake muse.ai shared by every tab of a browser (and every browser of a test)."""

    def __init__(
        self,
        *,
        status: int = 401,
        cookies: list[dict[str, Any]] | None = None,
        broken_fetches: int = 0,
        accepts: str | None = None,
        add_cookies_error: bool = False,
        session_body: str | None = None,
    ) -> None:
        self.status = status
        self.accepts = accepts  # add_cookies() with a cookie of this name turns the session 200
        self.add_cookies_error = add_cookies_error  # add_cookies() raises, as Playwright can
        self.added: list[list[dict[str, Any]]] = []  # what each add_cookies() call was given
        self.cleared: list[tuple[str, str, str]] = []  # (name, domain, path) of filtered clears
        self.session_body = session_body  # the JSON "status" of /api/session (D37); None: not JSON
        self.location: str | None = None  # every tab's address once set: a redirect (D37)
        self.title = "Muse"  # every tab's title (D40: a login error says where the tab stood)
        self.cookies = cookies if cookies is not None else [cookie("hatch_sess"), cookie("c_user")]
        self.broken_fetches = broken_fetches  # evaluate() raises "context destroyed" this often
        self.elements: dict[str, Element] = {}
        self.on_click: dict[str, Callable[[], None]] = {}
        self.actions: list[tuple[str, str, Any]] = []  # (kind, code, value or pick)
        # antidetect-audit T16: fields are emptied then typed key by key; `actions` still shows one
        # ("fill", code, value) per field, these say how it got there
        self.emptied: list[str] = []
        self.keys: dict[str, int] = {}
        self.fetches = 0
        self.contexts: list[MuseContext] = []

    # ----- script -----

    def show(self, *codes: str, **elements: Element) -> "MuseSite":
        """Elements that are there: `show("a.b")`, or `show(**{"a.b": Element(text=...)})`."""
        for code in codes:
            self.elements[value_of(code)] = Element()
        for code, element in elements.items():
            self.elements[value_of(code)] = element
        return self

    def login_page(self, *, works: bool = True, error: str | None = None) -> "MuseSite":
        """The login form; the password confirm logs in, or shows `error`."""
        self.show(*LOGIN_CODES[:-1])
        self.elements[value_of("login.error_login")] = Element(text=error or "", visible=False)

        def confirm() -> None:
            if error is not None:
                self.elements[value_of("login.error_login")].visible = True
            elif works:
                self.status = 200

        self.on_click[value_of("login.password_confirm")] = confirm
        return self

    def held_after_confirm(self, location: str) -> "MuseSite":
        """D37: the password goes through, but Meta holds the account and sends the tab to
        `location` (an auth.meta.com page); the session answers 200 with "unavailable"."""
        self.login_page(works=False)

        def confirm() -> None:
            self.status, self.session_body, self.location = 200, "unavailable", location

        self.on_click[value_of("login.password_confirm")] = confirm
        return self

    def when_clicked(self, code: str, effect: Callable[[], None]) -> "MuseSite":
        self.on_click[value_of(code)] = effect
        return self

    def hide(self, code: str) -> None:
        self.elements[value_of(code)].visible = False

    # ----- what happened -----

    def clicks(self) -> list[str]:
        return [code for kind, code, _ in self.actions if kind == "click"]

    def fills(self) -> list[tuple[str, str]]:
        return [(code, value) for kind, code, value in self.actions if kind == "fill"]

    def open_tabs(self) -> int:
        return sum(len(context.pages) for context in self.contexts)

    # ----- plugged into the launcher -----

    def context(self) -> "MuseContext":
        context = MuseContext(self)
        self.contexts.append(context)
        return context

    def fetch(self) -> dict[str, Any]:
        self.fetches += 1
        if self.broken_fetches:
            self.broken_fetches -= 1
            raise PlaywrightError(
                "Execution context was destroyed, most likely because of a navigation"
            )
        return {"status": self.status, "body": self.session_body}


def _code(selector: str) -> str:
    return selector.removeprefix("xpath=").removeprefix("//")


class MuseLocator:
    def __init__(self, page: "MusePage", selector: str, pick: str | None = None) -> None:
        self.page = page
        self.site = page.site
        self.value = selector.removeprefix("xpath=")
        self.code = _code(selector)
        self.pick = pick

    @property
    def first(self) -> "MuseLocator":
        return MuseLocator(self.page, "xpath=" + self.value, "first")

    @property
    def last(self) -> "MuseLocator":
        return MuseLocator(self.page, "xpath=" + self.value, "last")

    def _element(self) -> Element | None:
        return self.site.elements.get(self.value)

    async def wait_for(self, state: str = "visible", timeout: float | None = None) -> None:
        shown = self._element() is not None and self._element().visible  # type: ignore[union-attr]
        if (state == "visible") != shown:
            raise PlaywrightTimeout(f"Timeout {timeout}ms exceeded waiting for {self.value}")

    async def is_visible(self) -> bool:
        element = self._element()
        return element is not None and element.visible

    async def is_enabled(self) -> bool:
        element = self._element()
        if element is None:
            raise PlaywrightTimeout(f"no element {self.value}")
        if element.disabled_checks == -1:
            return False
        if element.disabled_checks > 0:
            element.disabled_checks -= 1
            return False
        return True

    async def inner_text(self) -> str:
        element = self._element()
        if element is None:
            raise PlaywrightTimeout(f"no element {self.value}")
        return element.text

    async def click(self, **_: object) -> None:
        if not await self.is_visible():
            raise PlaywrightTimeout(f"cannot click {self.value}: not visible")
        self.site.actions.append(("click", self.code, self.pick))
        if effect := self.site.on_click.get(self.value):
            effect()

    async def fill(self, value: str, **_: object) -> None:
        if not await self.is_visible():
            raise PlaywrightTimeout(f"cannot fill {self.value}: not visible")
        self.site.actions.append(("fill", self.code, value))

    async def clear(self, **_: object) -> None:
        if not await self.is_visible():
            raise PlaywrightTimeout(f"cannot clear {self.value}: not visible")
        self.site.emptied.append(self.code)
        self.site.actions.append(("fill", self.code, ""))

    async def press_sequentially(self, text: str, **_: object) -> None:
        """Keys go to the field; they extend the field's last ("fill", code, value)."""
        if not await self.is_visible():
            raise PlaywrightTimeout(f"cannot type into {self.value}: not visible")
        self.site.keys[self.code] = self.site.keys.get(self.code, 0) + len(text)
        actions = self.site.actions
        if actions and actions[-1][0] == "fill" and actions[-1][1] == self.code:
            actions[-1] = ("fill", self.code, actions[-1][2] + text)
        else:
            actions.append(("fill", self.code, text))


class MusePage:
    def __init__(self, context: "MuseContext") -> None:
        self.context = context
        self.site = context.site
        self._url = "about:blank"
        self.visited: list[str] = []
        self.closed = False

    @property
    def url(self) -> str:
        return self.site.location or self._url

    async def goto(self, url: str, **_: object) -> None:
        self._url = url
        self.visited.append(url)

    async def title(self) -> str:
        return self.site.title

    async def evaluate(self, script: str, arg: Any = None) -> Any:
        assert "fetch(" in script and arg == "/api/session?vm_state=live", "only the session check"
        return self.site.fetch()

    def locator(self, selector: str) -> MuseLocator:
        return MuseLocator(self, selector)

    async def close(self) -> None:
        self.closed = True
        if self in self.context.pages:
            self.context.pages.remove(self)


class MuseContext:
    def __init__(self, site: MuseSite) -> None:
        self.site = site
        self.pages: list[MusePage] = [MusePage(self)]  # a new browser opens with one blank tab

    async def new_page(self) -> MusePage:
        page = MusePage(self)
        self.pages.append(page)
        return page

    async def cookies(self) -> list[dict[str, Any]]:
        return [dict(item) for item in self.site.cookies]

    async def add_cookies(self, cookies: list[dict[str, Any]]) -> None:
        site = self.site
        site.added.append([dict(item) for item in cookies])
        if site.add_cookies_error:
            raise PlaywrightError("Cookie should have a valid expires")
        site.cookies.extend(dict(item) for item in cookies)
        if site.accepts is not None and any(item.get("name") == site.accepts for item in cookies):
            site.status = 200

    async def clear_cookies(
        self, name: str | None = None, domain: str | None = None, path: str | None = None
    ) -> None:
        """Every cookie, or (D38) the ones matching name, domain and path, as Playwright filters."""
        if name is None and domain is None and path is None:
            self.site.cookies.clear()
            return
        self.site.cleared.append((name or "", domain or "", path or ""))
        self.site.cookies = [c for c in self.site.cookies if _where(c) != (name, domain, path)]


def _where(cookie: dict[str, Any]) -> tuple[str, str, str]:
    """(name, domain, path) of a cookie once in the browser: a url cookie lives on its host at /."""
    if url := cookie.get("url"):
        return cookie["name"], urlsplit(url).hostname or "", "/"
    return cookie["name"], cookie.get("domain", ""), cookie.get("path") or "/"
