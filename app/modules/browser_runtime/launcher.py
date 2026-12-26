"""What the runtime needs from a browser launcher; CamoucatLauncher (Task 5) implements it."""

import asyncio
import contextlib
import logging
import warnings
from collections.abc import Callable
from typing import Any, Protocol

logger = logging.getLogger(__name__)


class LaunchError(Exception):
    """A launch failure with a message for the user (Vietnamese).

    `secrets` (for example the proxy password) are masked in `str` and `repr`.
    """

    def __init__(self, message: str, *, secrets: list[str] | tuple[str, ...] = ()) -> None:
        for secret in secrets:
            if secret:
                message = message.replace(secret, "***")
        super().__init__(message)
        self.message = message

    def __str__(self) -> str:
        return self.message

    def __repr__(self) -> str:
        return f"LaunchError({self.message!r})"


class Handle(Protocol):
    """One open browser."""

    context: Any
    """Playwright's `BrowserContext` of this browser; `submit_on` hands it to actions (D20)."""

    async def close(self) -> None: ...

    async def screenshot(self) -> bytes: ...

    def on_closed(self, callback: Callable[[], None]) -> None: ...

    def current_page_info(self) -> tuple[str, str]:
        """(url, title) of the current page."""
        ...


class Launcher(Protocol):
    """Opens browsers. `start` and `stop` bracket the runtime thread's life."""

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    async def launch(self, options: dict) -> Handle: ...


def socks5_auth_script(proxy: dict | None) -> str | None:
    """The init script that hands a SOCKS5 proxy's login to Juggler (D23), or None.

    Firefox through Playwright never sends a SOCKS5 username/password by itself. Juggler takes
    them from a `camoufoxProxyAuth:` init script (and drops it, so no page sees it); Camoucat adds
    that script for new_context() only, not for the persistent context this app opens.
    None for any other proxy (http, https, SOCKS5 without a login) or no proxy.
    """
    from camoucore.camoucat.ip import proxy_auth_init_script, socks5_auth

    _bare, auth = socks5_auth(proxy or None)
    return proxy_auth_init_script(auth) if auth else None


class ContextHandle:
    """A `Handle` over a Playwright `BrowserContext`.

    `current_page_info` is synchronous but Playwright's `page.title()` is async, so the title
    of each page is kept here and refreshed by a task whenever the page loads or navigates.
    """

    def __init__(self, context: Any) -> None:
        self.context = context
        self._pages: list[Any] = []
        self._titles: dict[Any, str] = {}
        self._tasks: set[asyncio.Future[None]] = set()
        for page in list(context.pages):
            self._watch(page)
        context.on("page", self._watch)

    def _watch(self, page: Any) -> None:
        self._pages.append(page)
        self._titles[page] = ""
        page.on("load", lambda *_: self._refresh(page))
        page.on("framenavigated", lambda *_: self._refresh(page))
        page.on("close", lambda *_: self._forget(page))
        self._refresh(page)

    def _forget(self, page: Any) -> None:
        if page in self._pages:
            self._pages.remove(page)
        self._titles.pop(page, None)

    def _refresh(self, page: Any) -> None:
        task = asyncio.ensure_future(self._read_title(page))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _read_title(self, page: Any) -> None:
        with contextlib.suppress(Exception):  # the page closed or navigated away meanwhile
            title = await page.title()
            if page in self._titles:
                self._titles[page] = title

    def _last_page(self) -> Any | None:
        return self._pages[-1] if self._pages else None

    async def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await self.context.close()

    async def screenshot(self) -> bytes:
        page = self._last_page()
        if page is None:
            raise LaunchError("Trình duyệt không có trang nào để chụp")
        return await page.screenshot(type="png")

    def on_closed(self, callback: Callable[[], None]) -> None:
        self.context.on("close", lambda *_: callback())

    def current_page_info(self) -> tuple[str, str]:
        page = self._last_page()
        if page is None:
            return "", ""
        return page.url, self._titles.get(page, "")


HUMANIZE_MOUSE_ONLY = ("mouse",)


def humanize_mouse() -> dict:
    """Camoucat's driver-side humanizing for the mouse only (antidetect-audit F3): a click moves
    the cursor along a person's path first. The keyboard stays raw: muse-login types key by key
    with its own pauses. Scrolling stays raw."""
    from camoucat.humanize import myuri, raw

    return {"mouse": myuri(), "keyboard": raw(), "scroll": raw()}


class CamoucatLauncher:
    """Opens real Camoucat (Firefox) browsers. `options` come from `camoucat_options`."""

    def __init__(self) -> None:
        self._playwright: Any = None

    async def start(self) -> None:
        from playwright.async_api import async_playwright

        self._playwright = await async_playwright().start()

    async def stop(self) -> None:
        if self._playwright is not None:
            playwright, self._playwright = self._playwright, None
            await playwright.stop()

    async def launch(self, options: dict) -> ContextHandle:
        from camoucat._warnings import LeakWarning
        from camoucat.async_api import AsyncNewBrowser

        if self._playwright is None:
            raise LaunchError("Trình duyệt chưa sẵn sàng (launcher chưa start)")
        options = {"humanize": humanize_mouse(), **options}  # a caller's own choice wins
        proxy = options.get("proxy") or {}
        secrets = [str(proxy.get("username") or ""), str(proxy.get("password") or "")]
        auth_script = socks5_auth_script(proxy)
        try:
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                context = await AsyncNewBrowser(self._playwright, **options)
        except Exception as error:
            # `from None`: the cause may carry the proxy login.
            raise LaunchError(f"Không mở được trình duyệt: {error}", secrets=secrets) from None
        for item in caught:
            if issubclass(item.category, LeakWarning):
                logger.warning("Camoucat LeakWarning: %s", item.message)
        if auth_script is not None:
            try:
                await context.add_init_script(script=auth_script)
            except Exception as error:
                with contextlib.suppress(Exception):
                    await context.close()
                raise LaunchError(
                    f"Không gắn được mật khẩu cho proxy SOCKS5: {error}", secrets=secrets
                ) from None
        return ContextHandle(context)
