"""D20: a window by default, and a clear refusal when the container has no display."""

import logging
from pathlib import Path

import pytest
from fastapi import FastAPI

from app.config import Settings
from app.main import create_app
from app.modules.browser_runtime import options as options_module
from app.modules.browser_runtime import service
from app.modules.browser_runtime.options import NO_DISPLAY
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.profiles.conftest import add_profile
from tests.support.browser import FakeLauncher


@pytest.fixture
def x11(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An X socket directory with the socket of display :0."""
    sockets = tmp_path / "x11"
    sockets.mkdir()
    (sockets / "X0").touch()
    monkeypatch.setattr(options_module, "X11_SOCKET_DIR", sockets)
    return sockets


@pytest.fixture
def headed(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={
            "browser_headed": True,
            "proxy_check_url": f"{ip_url}/ip",
            "proxy_check_timeout": 3,
        }
    )
    return runtime_app


def build(settings: Settings) -> None:
    """Create an app (which runs `register`), then undo what it registered globally."""
    app = create_app(settings)
    for hook in list(app.state.shutdown_hooks):
        hook()


def open_and_settle(app: FastAPI) -> int:
    with app.state.sessionmaker() as db:
        profile_id = add_profile(db).id
    assert service.open_profile(app, profile_id, "an") is True
    wait_until(lambda: service.runtime_of(app).status(profile_id).state != "starting")
    return profile_id


def test_headed_without_a_display_refuses_with_the_fix(
    headed: FastAPI, launcher: FakeLauncher, x11: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)

    profile_id = open_and_settle(headed)

    state = service.runtime_of(headed).status(profile_id)
    assert state.state == "failed" and state.reason == NO_DISPLAY
    assert launcher.calls_count == 0


def test_headed_with_a_display_opens_a_window(
    headed: FastAPI, launcher: FakeLauncher, x11: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DISPLAY", ":0")

    profile_id = open_and_settle(headed)

    assert service.runtime_of(headed).status(profile_id).state == "running"
    assert launcher.calls[0]["headless"] is False


def test_startup_warns_once_when_headed_has_no_display(
    settings: Settings, x11: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.delenv("DISPLAY", raising=False)
    caplog.set_level(logging.WARNING, logger="app.modules.browser_runtime")

    build(settings.model_copy(update={"browser_headed": True}))

    warnings = [r for r in caplog.records if r.name.startswith("app.modules.browser_runtime")]
    assert len(warnings) == 1
    assert "SC_BROWSER_HEADED" in warnings[0].getMessage()


def test_startup_is_quiet_when_headless_or_the_display_is_ready(
    settings: Settings, x11: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING, logger="app.modules.browser_runtime")
    monkeypatch.delenv("DISPLAY", raising=False)
    build(settings)  # headless: no display needed
    monkeypatch.setenv("DISPLAY", ":0")
    build(settings.model_copy(update={"browser_headed": True}))

    assert not [r for r in caplog.records if r.name.startswith("app.modules.browser_runtime")]
