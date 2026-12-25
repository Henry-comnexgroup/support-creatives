"""Fakes for the browser runtime tests: no real browser, no network."""

import asyncio
import base64
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# A valid 1x1 PNG.
PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
)


@dataclass
class FakeLaunchSpec:
    """Matches `SpecLike`, like profiles' LaunchSpec."""

    fingerprint: dict
    data_dir: Path
    proxy: dict | None = None


class FakeLocator:
    """What `page.locator(selector)` returns: records clicks and fills on its page, no DOM."""

    def __init__(self, page: "FakePage", selector: str) -> None:
        self.page = page
        self.selector = selector

    async def click(self, **_: object) -> None:
        self.page.actions.append(("click", self.selector, None))

    async def fill(self, value: str, **_: object) -> None:
        self.page.actions.append(("fill", self.selector, value))


class FakePage:
    """A tab: `goto` records the url and waits `context.goto_delay`; titles come from context."""

    def __init__(self, context: "FakeContext") -> None:
        self.context = context
        self.url = "about:blank"
        self.visited: list[str] = []
        self.actions: list[tuple[str, str, str | None]] = []

    async def goto(self, url: str, **_: object) -> None:
        self.url = url
        self.visited.append(url)
        if self.context.goto_delay:
            await asyncio.sleep(self.context.goto_delay)

    async def title(self) -> str:
        return self.context.titles.get(self.url, "")

    def locator(self, selector: str) -> FakeLocator:
        return FakeLocator(self, selector)


class FakeContext:
    """The part of Playwright's `BrowserContext` that browser modules use in tests (D20)."""

    def __init__(self, titles: dict[str, str] | None = None, goto_delay: float = 0) -> None:
        self.titles = dict(titles or {})
        self.goto_delay = goto_delay
        self.pages: list[FakePage] = [FakePage(self)]  # a new browser opens with one blank tab

    async def new_page(self) -> FakePage:
        page = FakePage(self)
        self.pages.append(page)
        return page


class FakeHandle:
    def __init__(
        self,
        *,
        url: str = "about:blank",
        title: str = "",
        hang_on_close: bool = False,
        launcher: "FakeLauncher | None" = None,
        context: Any = None,
    ) -> None:
        self.context = context if context is not None else FakeContext()
        self.url = url
        self.title = title
        self.hang_on_close = hang_on_close
        self.closed = False
        self._callbacks: list[Callable[[], None]] = []
        self._launcher = launcher

    async def close(self) -> None:
        if self.hang_on_close:
            await asyncio.Event().wait()
        self._mark_closed(count_close=True)

    async def screenshot(self) -> bytes:
        return PNG_1X1

    def on_closed(self, callback: Callable[[], None]) -> None:
        self._callbacks.append(callback)

    def current_page_info(self) -> tuple[str, str]:
        return self.url, self.title

    def simulate_closed(self) -> None:
        """The user closed the window: run the on_closed callbacks."""
        self._mark_closed(count_close=False)
        for callback in list(self._callbacks):
            callback()

    def _mark_closed(self, *, count_close: bool) -> None:
        if self.closed:
            return
        self.closed = True
        if self._launcher is not None:
            self._launcher.running -= 1
            if count_close:
                self._launcher.closed += 1


class FakeLauncher:
    """Scripted launcher.

    `failures`: {call index (0-based): exception}; `fail_when(options)`: exception or None.
    """

    def __init__(
        self,
        *,
        delay: float = 0,
        failures: dict[int, Exception] | None = None,
        fail_when: Callable[[dict], Exception | None] | None = None,
        hang_on_close: bool = False,
        titles: dict[str, str] | None = None,
        goto_delay: float = 0,
        context_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.context_factory = context_factory
        self.titles = titles or {}
        self.goto_delay = goto_delay
        self.delay = delay
        self.failures = failures or {}
        self.fail_when = fail_when
        self.hang_on_close = hang_on_close
        self.calls: list[dict] = []
        self.handles: list[FakeHandle] = []
        self.concurrent_launches = 0
        self.max_concurrent_launches = 0
        self.running = 0  # open browsers
        self.closed = 0
        self.started = 0
        self.stopped = 0

    @property
    def calls_count(self) -> int:
        return len(self.calls)

    async def start(self) -> None:
        self.started += 1

    async def stop(self) -> None:
        self.stopped += 1

    async def launch(self, options: dict) -> FakeHandle:
        index = len(self.calls)
        self.calls.append(options)
        self.concurrent_launches += 1
        self.max_concurrent_launches = max(self.max_concurrent_launches, self.concurrent_launches)
        try:
            if self.delay:
                await asyncio.sleep(self.delay)
            error = self.failures.get(index) or (
                self.fail_when(options) if self.fail_when else None
            )
            if error is not None:
                raise error
            handle = FakeHandle(
                hang_on_close=self.hang_on_close,
                launcher=self,
                context=self.context_factory()
                if self.context_factory
                else FakeContext(self.titles, self.goto_delay),
            )
            self.handles.append(handle)
            self.running += 1
            return handle
        finally:
            self.concurrent_launches -= 1
