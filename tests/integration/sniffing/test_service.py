"""SniffManager against the real runtime with a fake launcher whose browsers have fake contexts."""

import asyncio
import json

import pytest
from fastapi import FastAPI

from app.modules.browser_runtime import service as browser
from app.modules.browser_runtime.runtime import PreparedOpen
from app.modules.sniffing import service, store
from tests.integration.sniffing.conftest import wait_until
from tests.support.browser import FakeLauncher
from tests.unit.sniffing.fakes import FakeRequest, FakeResponse, FakeWebSocket

ACTOR = "admin@x.local"


def open_browser(app: FastAPI, profile_id: int = 1) -> None:
    runtime = browser.runtime_of(app)

    async def prepare() -> PreparedOpen:
        return PreparedOpen({}, direct=True)

    assert runtime.submit_open(profile_id, ACTOR, prepare)
    wait_until(lambda: runtime.status(profile_id).state == "running")


def on_runtime_loop(app: FastAPI, coro) -> None:
    """Run a coroutine on the runtime's loop (test only: it reaches for the private loop)."""
    asyncio.run_coroutine_threadsafe(coro, browser.runtime_of(app)._loop).result(5)


def context_closed(app: FastAPI, launcher: FakeLauncher) -> None:
    """Playwright tells the context's listeners on the runtime loop when the browser closes."""
    context = launcher.handles[0].context

    async def emit() -> None:
        context.emit("close", context)

    on_runtime_loop(app, emit())


def lines(app: FastAPI, name: str, profile_id: int = 1) -> list[dict]:
    path = store.resolve(app.state.settings.data_dir, profile_id, name)
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def fetch(app: FastAPI, launcher: FakeLauncher, url: str) -> None:
    """Playwright emits events on the runtime's loop, so the fake does too."""
    context = launcher.handles[0].context
    request = FakeRequest(url)

    async def emit() -> None:
        context.simple(request, FakeResponse(request, 200, {"Content-Type": "text/plain"}, b"hi"))

    on_runtime_loop(app, emit())


def websocket_frames(app: FastAPI, launcher: FakeLauncher, count: int) -> None:
    """A tab opened while recording opens a WebSocket that receives `count` frames."""
    context = launcher.handles[0].context

    async def emit() -> None:
        page = context.new_page()
        sock = FakeWebSocket()
        page.emit("websocket", sock)
        for i in range(count):
            sock.emit("framereceived", f"m{i}")

    on_runtime_loop(app, emit())


def test_start_record_stop_writes_the_file(runtime_app: FastAPI, launcher: FakeLauncher) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    started = manager.start(1, "shop-a", ACTOR)
    assert started.recording and manager.recording_ids() == {1}
    fetch(runtime_app, launcher, "https://x.com/a")
    wait_until(lambda: manager.info(1).entries == 1)
    done = manager.stop(1)
    assert not done.recording and done.entries == 1 and done.reason == "user"
    assert manager.recording_ids() == set() and manager.info(1) == done
    meta, entry, end = lines(runtime_app, done.name)
    assert meta["profile_name"] == "shop-a" and meta["started_by"] == ACTOR
    assert entry["url"] == "https://x.com/a" and end["reason"] == "user"
    assert launcher.handles[0].context.listener_count() == 0


def test_cannot_start_without_a_running_browser(runtime_app: FastAPI) -> None:
    manager = service.manager_of(runtime_app)
    with pytest.raises(service.SniffError, match="chưa chạy"):  # no runtime at all
        manager.start(1, "x", ACTOR)
    browser.runtime_of(runtime_app)
    with pytest.raises(service.SniffError, match="chưa chạy"):  # a runtime, but no browser
        manager.start(1, "x", ACTOR)
    assert not store.profile_dir(runtime_app.state.settings.data_dir, 1).exists() or not list(
        store.profile_dir(runtime_app.state.settings.data_dir, 1).iterdir()
    )


def test_second_start_is_refused(runtime_app: FastAPI) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    manager.start(1, "x", ACTOR)
    with pytest.raises(service.SniffError, match="Đang sniff"):
        manager.start(1, "x", ACTOR)
    manager.stop(1)


def test_stop_without_recording_is_refused(runtime_app: FastAPI) -> None:
    with pytest.raises(service.SniffError):
        service.manager_of(runtime_app).stop(1)


def test_a_context_that_cannot_be_listened_to_is_refused_and_leaves_nothing(
    runtime_app: FastAPI,
) -> None:
    runtime_app.state.browser_launcher_factory = lambda: FakeLauncher()  # main's plain fake context
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    with pytest.raises(service.SniffError, match="Không bắt đầu"):
        manager.start(1, "x", ACTOR)
    assert manager.recording_ids() == set()
    folder = store.profile_dir(runtime_app.state.settings.data_dir, 1)
    assert not folder.exists() or not list(folder.iterdir())


def test_closing_the_browser_while_recording_ends_the_file(
    runtime_app: FastAPI, launcher: FakeLauncher
) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    manager.start(1, "x", ACTOR)
    fetch(runtime_app, launcher, "https://x.com/a")
    wait_until(lambda: manager.info(1).entries == 1)
    launcher.handles[0].simulate_closed()
    context_closed(runtime_app, launcher)
    wait_until(lambda: not manager.info(1).recording)
    info = manager.info(1)
    assert info.reason == "browser-closed" and info.entries == 1
    assert lines(runtime_app, info.name)[-1]["reason"] == "browser-closed"


def test_closing_through_the_runtime_ends_the_file(
    runtime_app: FastAPI, launcher: FakeLauncher
) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    manager.start(1, "x", ACTOR)
    runtime = browser.runtime_of(runtime_app)
    assert runtime.submit_close(1)
    launcher.handles[0].simulate_closed()  # the fake only reports a close when told to
    context_closed(runtime_app, launcher)
    wait_until(lambda: not manager.info(1).recording)
    assert manager.info(1).reason == "browser-closed"


def test_app_shutdown_closes_the_file_before_the_runtime(
    runtime_app: FastAPI, launcher: FakeLauncher
) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    info = manager.start(1, "x", ACTOR)
    hooks = runtime_app.state.shutdown_hooks
    assert hooks.index(manager.shutdown) < hooks.index(browser.runtime_of(runtime_app).shutdown)
    manager.shutdown()
    assert lines(runtime_app, info.name)[-1]["reason"] == "app-stop"


def test_start_again_forgets_the_last_result(runtime_app: FastAPI) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    manager.start(1, "x", ACTOR)
    first = manager.stop(1)
    second = manager.start(1, "x", ACTOR)
    assert (manager.info(1).recording and second.name != first.name) or second.recording
    manager.stop(1)


def test_manager_is_created_once_and_hook_registered_once(runtime_app: FastAPI) -> None:
    assert service.manager_of(runtime_app) is service.manager_of(runtime_app)
    assert runtime_app.state.shutdown_hooks.count(service.manager_of(runtime_app).shutdown) == 1


def test_info_counts_websocket_frames(runtime_app: FastAPI, launcher: FakeLauncher) -> None:
    open_browser(runtime_app)
    manager = service.manager_of(runtime_app)
    manager.start(1, "shop-a", ACTOR)
    assert manager.info(1).ws_frames == 0
    websocket_frames(runtime_app, launcher, 3)
    wait_until(lambda: manager.info(1).ws_frames == 3)
    done = manager.stop(1)
    assert (done.entries, done.ws_frames) == (1, 3)  # the WebSocket's open line, then its frames
    assert lines(runtime_app, done.name)[-1]["ws_frames"] == 3
