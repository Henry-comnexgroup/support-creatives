import asyncio
import logging
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from app.modules.browser_runtime.launcher import LaunchError
from app.modules.browser_runtime.runtime import BrowserRuntime, PreparedOpen, RunState
from tests.support.browser import PNG_1X1, FakeLauncher


def wait_until(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met in time")


def ok_prepare(options: dict | None = None, *, direct: bool = False):
    async def prepare() -> PreparedOpen:
        return PreparedOpen(options=options or {"user_data_dir": Path("x")}, direct=direct)

    return prepare


@pytest.fixture
def make_runtime():
    runtimes: list[BrowserRuntime] = []

    def make(
        launcher: FakeLauncher, concurrency: int = 3, timeout: float = 5, headed: bool = False
    ) -> BrowserRuntime:
        runtime = BrowserRuntime(launcher, concurrency, timeout, "window" if headed else "headless")
        runtime.start()
        runtimes.append(runtime)
        return runtime

    yield make
    for runtime in runtimes:
        runtime.shutdown(timeout_each=0.5)


def test_open_goes_starting_then_running(make_runtime) -> None:
    launcher = FakeLauncher(delay=0.2)
    runtime = make_runtime(launcher)

    assert runtime.submit_open(1, "alice", ok_prepare(direct=True)) is True
    state = runtime.status(1)
    assert state is not None and state.state == "starting" and state.actor == "alice"
    wait_until(lambda: runtime.status(1).state == "running")

    state = runtime.status(1)
    assert state.direct is True and state.reason is None
    assert state.since.tzinfo is not None
    assert runtime.running_ids() == {1}
    assert launcher.started == 1


def test_on_opened_runs_before_running(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())
    seen: list[str] = []

    async def on_opened() -> None:
        seen.append(runtime.status(1).state)

    runtime.submit_open(1, "a", ok_prepare(), on_opened)
    wait_until(lambda: runtime.status(1).state == "running")

    assert seen == ["starting"]


def test_close_goes_stopping_then_gone(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)
    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "running")
    handle = launcher.handles[0]
    real_close = handle.close

    async def slow_close() -> None:
        await asyncio.sleep(0.3)
        await real_close()

    handle.close = slow_close  # type: ignore[method-assign]

    assert runtime.submit_close(1) is True
    assert runtime.status(1).state == "stopping"
    wait_until(lambda: runtime.status(1) is None)

    assert runtime.running_ids() == set()
    assert launcher.closed == 1


def test_close_when_not_running_is_refused(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())

    assert runtime.submit_close(1) is False


def test_second_open_refused_and_state_kept(make_runtime) -> None:
    launcher = FakeLauncher(delay=0.2)
    runtime = make_runtime(launcher)
    assert runtime.submit_open(1, "alice", ok_prepare()) is True
    before = runtime.status(1)

    assert runtime.submit_open(1, "bob", ok_prepare()) is False
    assert runtime.status(1) == before
    wait_until(lambda: runtime.status(1).state == "running")
    assert runtime.submit_open(1, "bob", ok_prepare()) is False
    assert runtime.status(1).actor == "alice"
    assert launcher.calls_count == 1


def test_concurrency_limit(make_runtime) -> None:
    launcher = FakeLauncher(delay=0.1)
    runtime = make_runtime(launcher, concurrency=3)

    for pid in range(5):
        assert runtime.submit_open(pid, "a", ok_prepare()) is True
        assert runtime.status(pid).state == "starting"
    wait_until(lambda: runtime.running_ids() == set(range(5)))

    assert launcher.max_concurrent_launches == 3


def test_timeout_marks_failed(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher(delay=10), timeout=0.2)

    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Mở trình duyệt quá 0.2 giây"
    assert runtime.running_ids() == set()


def test_timeout_covers_prepare(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher(), timeout=0.2)

    async def slow_prepare() -> PreparedOpen:
        await asyncio.sleep(10)
        raise AssertionError("unreachable")

    runtime.submit_open(1, "a", slow_prepare)
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Mở trình duyệt quá 0.2 giây"


def test_launch_error_keeps_message(make_runtime) -> None:
    launcher = FakeLauncher(failures={0: LaunchError("Thiếu DISPLAY")})
    runtime = make_runtime(launcher)

    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Thiếu DISPLAY"


def test_prepare_launch_error_skips_launcher(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)

    async def prepare() -> PreparedOpen:
        raise LaunchError("Proxy lỗi: hết giờ")

    runtime.submit_open(1, "a", prepare)
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Proxy lỗi: hết giờ"
    assert launcher.calls_count == 0


def test_unexpected_error_is_generic_and_logged_without_options(
    make_runtime, caplog: pytest.LogCaptureFixture
) -> None:
    launcher = FakeLauncher(failures={0: RuntimeError("boom")})
    runtime = make_runtime(launcher)

    with caplog.at_level(logging.ERROR):
        runtime.submit_open(1, "a", ok_prepare({"proxy": {"password": "hunter2"}}))
        wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Lỗi không mong đợi khi mở trình duyệt"
    assert "boom" in caplog.text and "Traceback" in caplog.text
    assert "hunter2" not in caplog.text


def test_failed_state_allows_reopen(make_runtime) -> None:
    launcher = FakeLauncher(failures={0: LaunchError("lỗi")})
    runtime = make_runtime(launcher)
    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.submit_open(1, "a", ok_prepare()) is True
    wait_until(lambda: runtime.status(1).state == "running")


def test_on_opened_failure_closes_browser(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)

    async def on_opened() -> None:
        raise RuntimeError("db down")

    runtime.submit_open(1, "a", ok_prepare(), on_opened)
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Lỗi không mong đợi khi mở trình duyệt"
    wait_until(lambda: launcher.closed == 1)


def test_headed_browser_closed_by_user_leaves_list(
    make_runtime, caplog: pytest.LogCaptureFixture
) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher, headed=True)
    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "running")

    with caplog.at_level(logging.WARNING):
        launcher.handles[0].simulate_closed()

    assert runtime.status(1) is None
    assert runtime.running_ids() == set()
    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert runtime.submit_open(1, "a", ok_prepare()) is True


def test_headless_browser_that_stops_is_failed_with_ram_hint(
    make_runtime, caplog: pytest.LogCaptureFixture
) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)
    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "running")

    with caplog.at_level(logging.WARNING):
        launcher.handles[0].simulate_closed()

    state = runtime.status(1)
    assert state is not None and state.state == "failed"
    assert state.reason == "Trình duyệt dừng đột ngột. Có thể máy không đủ RAM."
    assert runtime.running_ids() == set()
    assert any(r.levelno == logging.WARNING for r in caplog.records)
    assert runtime.submit_open(1, "a", ok_prepare()) is True  # can be reopened


@pytest.mark.parametrize(
    "reason",
    ["Browser has been closed", "Target closed", "Target page, context or browser has been closed"],
)
def test_launch_error_saying_the_process_stopped_adds_ram_hint(make_runtime, reason: str) -> None:
    launcher = FakeLauncher(failures={0: LaunchError(f"Không mở được trình duyệt: {reason}")})
    runtime = make_runtime(launcher)

    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == (
        f"Không mở được trình duyệt: {reason}. Có thể máy không đủ RAM."
    )


def test_other_launch_error_keeps_its_reason_without_ram_hint(make_runtime) -> None:
    launcher = FakeLauncher(failures={0: LaunchError("Không mở được trình duyệt: Firefox lỗi X")})
    runtime = make_runtime(launcher)

    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == "Không mở được trình duyệt: Firefox lỗi X"


def test_ram_hint_is_not_added_twice(make_runtime) -> None:
    message = "Trình duyệt dừng đột ngột. Có thể máy không đủ RAM."
    launcher = FakeLauncher(failures={0: LaunchError(message)})
    runtime = make_runtime(launcher)

    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "failed")

    assert runtime.status(1).reason == message


def test_screenshot_and_page_info(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)
    assert runtime.screenshot(1) is None and runtime.page_info(1) is None
    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "running")
    launcher.handles[0].url = "https://example.com"
    launcher.handles[0].title = "Ví dụ"

    assert runtime.screenshot(1) == PNG_1X1
    assert runtime.page_info(1) == ("https://example.com", "Ví dụ")


def test_shutdown_closes_all_handles(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)
    for pid in (1, 2):
        runtime.submit_open(pid, "a", ok_prepare())
    wait_until(lambda: runtime.running_ids() == {1, 2})

    runtime.shutdown()

    assert launcher.closed == 2 and launcher.stopped == 1
    assert runtime.running_ids() == set()


def test_shutdown_not_blocked_by_hanging_handle(make_runtime) -> None:
    launcher = FakeLauncher(hang_on_close=True)
    runtime = make_runtime(launcher)
    runtime.submit_open(1, "a", ok_prepare())
    wait_until(lambda: runtime.status(1).state == "running")

    started = time.monotonic()
    runtime.shutdown(timeout_each=0.3)

    assert time.monotonic() - started < 3
    assert launcher.stopped == 1


def test_shutdown_twice_and_without_start() -> None:
    BrowserRuntime(FakeLauncher(), 1, 1).shutdown()
    launcher = FakeLauncher()
    runtime = BrowserRuntime(launcher, 1, 1)
    runtime.start()
    runtime.shutdown()
    runtime.shutdown()

    assert launcher.stopped == 1


def test_open_after_shutdown_is_refused() -> None:
    runtime = BrowserRuntime(FakeLauncher(), 1, 1)
    runtime.start()
    runtime.shutdown()

    assert runtime.submit_open(1, "a", ok_prepare()) is False


def test_shutdown_cancels_pending_open(make_runtime) -> None:
    launcher = FakeLauncher(delay=10)
    runtime = make_runtime(launcher)
    runtime.submit_open(1, "a", ok_prepare())

    runtime.shutdown(timeout_each=0.3)

    assert runtime.running_ids() == set()
    assert runtime.status(1) is None


def test_run_state_is_immutable() -> None:
    import dataclasses

    state = RunState(
        state="starting", reason=None, since=__import__("datetime").datetime.now(), actor=None
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        state.state = "running"  # type: ignore[misc]


# ----- D37: stream -----


class FakeDisplays:
    def __init__(self) -> None:
        self.started: list[int] = []
        self.stopped: list[int] = []
        self.all_stopped = False
        self.fail = False

    def start(self, profile_id: int) -> str:
        if self.fail:
            raise LaunchError("Không mở được màn hình ảo (Xvfb) cho chế độ stream")
        self.started.append(profile_id)
        return f":{100 + profile_id}"

    def port(self, profile_id: int) -> int | None:
        return 5900 + profile_id if profile_id in self.started else None

    def stop(self, profile_id: int) -> None:
        self.stopped.append(profile_id)
        if profile_id in self.started:
            self.started.remove(profile_id)

    def stop_all(self) -> None:
        self.all_stopped = True


@pytest.fixture
def stream_runtime():
    runtimes: list[BrowserRuntime] = []

    def make(launcher: FakeLauncher, displays: FakeDisplays) -> BrowserRuntime:
        runtime = BrowserRuntime(launcher, 3, 5, "stream", displays)  # type: ignore[arg-type]
        runtime.start()
        runtimes.append(runtime)
        return runtime

    yield make
    for runtime in runtimes:
        runtime.shutdown(timeout_each=0.5)


def test_a_stream_browser_draws_on_its_own_screen(stream_runtime) -> None:
    launcher, displays = FakeLauncher(), FakeDisplays()
    runtime = stream_runtime(launcher, displays)

    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "running")

    assert launcher.calls[0]["virtual_display"] == ":103"
    assert runtime.stream_port(3) == 5903
    assert runtime.stream_port(4) is None


def test_closing_a_stream_browser_stops_its_screen(stream_runtime) -> None:
    launcher, displays = FakeLauncher(), FakeDisplays()
    runtime = stream_runtime(launcher, displays)
    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "running")

    runtime.submit_close(3)
    wait_until(lambda: runtime.status(3) is None)

    wait_until(lambda: displays.stopped == [3])
    assert runtime.stream_port(3) is None


def test_a_stream_browser_closed_from_inside_stops_its_screen(stream_runtime) -> None:
    launcher, displays = FakeLauncher(), FakeDisplays()
    runtime = stream_runtime(launcher, displays)
    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "running")

    launcher.handles[0].simulate_closed()

    assert runtime.status(3) is None  # a person can close it, as with a window
    wait_until(lambda: displays.stopped == [3])


def test_a_failed_stream_open_stops_its_screen(stream_runtime) -> None:
    launcher = FakeLauncher(failures={0: LaunchError("boom")})
    displays = FakeDisplays()
    runtime = stream_runtime(launcher, displays)

    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "failed")

    assert displays.stopped == [3]


def test_a_screen_that_cannot_start_fails_the_open_with_its_reason(stream_runtime) -> None:
    launcher, displays = FakeLauncher(), FakeDisplays()
    displays.fail = True
    runtime = stream_runtime(launcher, displays)

    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "failed")

    assert "màn hình ảo" in runtime.status(3).reason
    assert launcher.calls == []


def test_shutdown_stops_every_screen(stream_runtime) -> None:
    launcher, displays = FakeLauncher(), FakeDisplays()
    runtime = stream_runtime(launcher, displays)
    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "running")

    runtime.shutdown(timeout_each=0.5)

    assert displays.all_stopped


def test_without_stream_there_is_no_screen_and_no_port(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher, headed=True)
    runtime.submit_open(3, "a", ok_prepare())
    wait_until(lambda: runtime.status(3).state == "running")

    assert "virtual_display" not in launcher.calls[0]
    assert runtime.stream_port(3) is None
