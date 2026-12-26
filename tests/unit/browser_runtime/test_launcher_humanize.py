"""antidetect-audit T16: every browser moves the mouse like a person (Camoucat's myuri)."""

import asyncio
from typing import Any

import pytest

from app.modules.browser_runtime import launcher as launcher_module
from app.modules.browser_runtime.launcher import CamoucatLauncher


class _Context:
    def __init__(self) -> None:
        self.pages: list[Any] = []

    def on(self, *_: Any) -> None:
        pass


def launch_options(monkeypatch: pytest.MonkeyPatch, options: dict) -> dict:
    import camoucat.async_api

    seen: dict = {}

    async def fake_new_browser(_playwright: Any, **given: Any) -> _Context:
        seen.update(given)
        return _Context()

    monkeypatch.setattr(camoucat.async_api, "AsyncNewBrowser", fake_new_browser)
    launcher = CamoucatLauncher()
    launcher._playwright = object()
    asyncio.run(launcher.launch(options))
    return seen


def test_the_mouse_is_humanized_and_the_keyboard_and_scroll_are_left_raw(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from camoucat.humanize import myuri, raw

    given = launch_options(monkeypatch, {"persistent_context": True})

    assert given["humanize"] == {"mouse": myuri(), "keyboard": raw(), "scroll": raw()}
    assert launcher_module.HUMANIZE_MOUSE_ONLY == ("mouse",)


def test_a_caller_choice_of_humanize_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    given = launch_options(monkeypatch, {"persistent_context": True, "humanize": False})

    assert given["humanize"] is False
