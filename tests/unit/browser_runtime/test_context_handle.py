import asyncio
from collections.abc import Callable
from typing import Any

import pytest

from app.modules.browser_runtime.launcher import CamoucatLauncher, ContextHandle, LaunchError


class FakePage:
    def __init__(self, url: str = "about:blank", title: str = "") -> None:
        self.url = url
        self._title = title
        self.handlers: dict[str, Callable[..., None]] = {}
        self.shots = 0

    def on(self, event: str, handler: Callable[..., None]) -> None:
        self.handlers[event] = handler

    async def title(self) -> str:
        return self._title

    async def screenshot(self, **kwargs: Any) -> bytes:
        self.shots += 1
        return b"\x89PNG-" + kwargs["type"].encode()

    def navigate(self, url: str, title: str) -> None:
        self.url, self._title = url, title
        self.handlers["framenavigated"]()


class FakeContext:
    def __init__(self, pages: list[FakePage]) -> None:
        self.pages = pages
        self.handlers: dict[str, Callable[..., None]] = {}
        self.closed = False

    def on(self, event: str, handler: Callable[..., None]) -> None:
        self.handlers[event] = handler

    async def close(self) -> None:
        self.closed = True
        self.handlers["close"]()


def test_page_info_follows_navigation_and_the_last_opened_page() -> None:
    async def scenario() -> None:
        first = FakePage()
        context = FakeContext([first])
        handle = ContextHandle(context)
        assert handle.current_page_info() == ("about:blank", "")

        first.navigate("https://a.test/", "A")
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert handle.current_page_info() == ("https://a.test/", "A")

        second = FakePage("https://b.test/", "B")
        context.handlers["page"](second)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert handle.current_page_info() == ("https://b.test/", "B")
        assert await handle.screenshot() == b"\x89PNG-png"
        assert second.shots == 1

        second.handlers["close"]()
        assert handle.current_page_info() == ("https://a.test/", "A")
        first.handlers["close"]()
        assert handle.current_page_info() == ("", "")
        with pytest.raises(LaunchError):
            await handle.screenshot()

    asyncio.run(scenario())


def test_on_closed_fires_when_the_context_closes() -> None:
    async def scenario() -> None:
        context = FakeContext([FakePage()])
        handle = ContextHandle(context)
        calls: list[int] = []
        handle.on_closed(lambda: calls.append(1))
        await handle.close()
        assert context.closed
        assert calls == [1]

    asyncio.run(scenario())


def test_launch_before_start_is_a_launch_error() -> None:
    with pytest.raises(LaunchError):
        asyncio.run(CamoucatLauncher().launch({}))
