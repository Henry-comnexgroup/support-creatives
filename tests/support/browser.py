"""Fakes for the browser runtime tests: no real browser, no network."""

import asyncio
import base64
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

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


class FakeHandle:
    def __init__(
        self,
        *,
        url: str = "about:blank",
        title: str = "",
        hang_on_close: bool = False,
        launcher: "FakeLauncher | None" = None,
    ) -> None:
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
    ) -> None:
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
            handle = FakeHandle(hang_on_close=self.hang_on_close, launcher=self)
            self.handles.append(handle)
            self.running += 1
            return handle
        finally:
            self.concurrent_launches -= 1
