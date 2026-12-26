"""antidetect-audit F4: tool-muse's Chrome shows the profile's place and hides automation less badly."""

from __future__ import annotations

from typing import Any

import pytest

from tool_muse.engine import browser as _d
from tool_muse.engine.muse import MuseEngine, chrome_identity


class _Page:
    def __init__(self, status: int) -> None:
        self.url = "about:blank"
        self.status = status
        self.visited: list[str] = []

    def goto(self, url: str, **_: Any) -> None:
        self.url = url
        self.visited.append(url)

    def evaluate(self, script: str, arg: Any = None) -> Any:
        assert "fetch(" in script and arg.endswith("/api/session?vm_state=live")
        return self.status


class _Context:
    def __init__(self, status: int = 200) -> None:
        self.pages = [_Page(status)]
        self._ssp_profile = ""

    @property
    def request(self) -> Any:  # Playwright's own HTTP client: Node's TLS, not Chrome's
        raise AssertionError("the session must be asked from a Chrome tab")


class _Chromium:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] = {}

    def launch_persistent_context(self, **kwargs: Any) -> _Context:
        self.kwargs = kwargs
        return _Context()


class _Playwright:
    def __init__(self) -> None:
        self.chromium = _Chromium()


def test_chrome_takes_the_profile_s_time_zone_and_language() -> None:
    assert chrome_identity({"timezone": "America/Chicago", "locale": "en-US"}) == {
        "timezone_id": "America/Chicago",
        "args": ["--lang=en-US", "--accept-lang=en-US,en"],
    }
    assert chrome_identity({"locale": "vi-VN"})["args"] == ["--lang=vi-VN", "--accept-lang=vi-VN,vi"]


def test_without_a_place_chrome_stays_as_before_in_english() -> None:
    assert chrome_identity({}) == {"timezone_id": None, "args": ["--lang=en-US", "--accept-lang=en-US,en"]}


def launch(account: dict, **flags: Any) -> dict:
    engine = MuseEngine({"browser": "chromium"}, None)
    p = _Playwright()
    engine._launch(p, {"id": "gmail-1", "email": "gmail-1", **account}, **flags)
    return p.chromium.kwargs


def test_the_launch_carries_the_place_and_drops_the_automation_switch() -> None:
    kwargs = launch({"timezone": "America/Chicago", "locale": "en-US"}, headless=True)

    assert kwargs["timezone_id"] == "America/Chicago"
    assert "--lang=en-US" in kwargs["args"] and "--accept-lang=en-US,en" in kwargs["args"]
    assert "locale" not in kwargs  # Playwright's locale sends a bare "en-US" Accept-Language
    assert kwargs["ignore_default_args"] == ["--enable-automation"]


def test_without_a_time_zone_none_is_forced() -> None:
    assert "timezone_id" not in launch({}, headless=True)


def test_a_session_check_opens_a_window_off_screen_not_a_headless_chrome() -> None:
    kwargs = launch({}, headless=True, passive=True)

    assert kwargs["headless"] is False  # headless Chrome says "HeadlessChrome" in its user agent
    assert all(arg in kwargs["args"] for arg in _d.OFFSCREEN_ARGS)


@pytest.mark.parametrize(("status", "answer"), [(200, "in"), (401, "out"), (403, "out"), (500, "")])
def test_the_session_is_asked_from_a_chrome_tab_on_muse(status: int, answer: str) -> None:
    ctx = _Context(status)

    assert MuseEngine._session(ctx) == answer
    assert ctx.pages[0].visited == ["https://muse.ai/"]
