"""D20: `submit_on` runs a later module's work on the browser of a running profile."""

import asyncio
import logging
import threading
import time
from typing import Any

import pytest

from app.modules.browser_runtime.launcher import LaunchError
from app.modules.browser_runtime.runtime import (
    BrowserRuntime,
    ProfileClosed,
    ProfileNotRunning,
)
from tests.support.browser import FakeContext, FakeLauncher
from tests.unit.browser_runtime.test_runtime import ok_prepare, wait_until


@pytest.fixture
def make_runtime():
    runtimes: list[BrowserRuntime] = []

    def make(launcher: FakeLauncher, headed: bool = False) -> BrowserRuntime:
        runtime = BrowserRuntime(launcher, 3, 5, "window" if headed else "headless")
        runtime.start()
        runtimes.append(runtime)
        return runtime

    yield make
    for runtime in runtimes:
        runtime.shutdown(timeout_each=0.5)


def running(runtime: BrowserRuntime, *profile_ids: int) -> None:
    for pid in profile_ids:
        assert runtime.submit_open(pid, "an", ok_prepare()) is True
    wait_until(lambda: all(runtime.status(pid).state == "running" for pid in profile_ids))


async def read_title(context: Any) -> str:
    page = context.pages[-1] if context.pages else await context.new_page()
    await page.goto("http://site.test/")
    return await page.title()


def test_the_action_gets_the_profile_context_and_returns_through_the_future(
    make_runtime,
) -> None:
    launcher = FakeLauncher(titles={"http://site.test/": "Trang thử"})
    runtime = make_runtime(launcher)
    running(runtime, 1)

    assert runtime.submit_on(1, read_title).result(5) == "Trang thử"

    context = launcher.handles[0].context
    assert isinstance(context, FakeContext)
    assert context.pages[-1].visited == ["http://site.test/"]


@pytest.mark.parametrize("situation", ["never opened", "starting", "failed"])
def test_a_profile_that_is_not_running_is_refused_at_once(make_runtime, situation: str) -> None:
    launcher = FakeLauncher(delay=1 if situation == "starting" else 0)
    if situation == "failed":
        launcher = FakeLauncher(failures={0: RuntimeError("boom")})
    runtime = make_runtime(launcher)
    if situation != "never opened":
        runtime.submit_open(1, "an", ok_prepare())
    if situation == "failed":
        wait_until(lambda: runtime.status(1).state == "failed")

    with pytest.raises(ProfileNotRunning) as error:
        runtime.submit_on(1, read_title)
    assert error.value.profile_id == 1


def test_actions_on_one_profile_run_one_after_the_other(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())
    running(runtime, 1)
    log: list[str] = []

    def step(name: str):
        async def action(context: Any) -> None:
            log.append(f"{name} start")
            await asyncio.sleep(0.15)
            log.append(f"{name} end")

        return action

    first, second = runtime.submit_on(1, step("a")), runtime.submit_on(1, step("b"))
    first.result(5), second.result(5)

    assert log == ["a start", "a end", "b start", "b end"]


def test_actions_on_different_profiles_overlap(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())
    running(runtime, 1, 2)
    inside = 0
    peak = 0

    async def action(context: Any) -> None:
        nonlocal inside, peak
        inside += 1
        peak = max(peak, inside)
        await asyncio.sleep(0.15)
        inside -= 1

    futures = [runtime.submit_on(1, action), runtime.submit_on(2, action)]
    for future in futures:
        future.result(5)

    assert peak == 2


def test_a_slow_action_times_out_and_the_browser_stays_open(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())
    running(runtime, 1)

    async def stuck(context: Any) -> None:
        await asyncio.Event().wait()

    with pytest.raises(TimeoutError):
        runtime.submit_on(1, stuck, timeout=0.2).result(5)

    assert runtime.status(1).state == "running"
    assert runtime.submit_on(1, lambda c: asyncio.sleep(0, "next")).result(5) == "next"


def test_waiting_for_the_profile_counts_towards_the_timeout(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())
    running(runtime, 1)

    first = runtime.submit_on(1, lambda c: asyncio.sleep(0.5))
    second = runtime.submit_on(1, lambda c: asyncio.sleep(0), timeout=0.2)

    with pytest.raises(TimeoutError):
        second.result(5)
    first.result(5)


def test_close_cancels_the_running_and_the_waiting_action_before_closing(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)
    running(runtime, 1)
    handle = launcher.handles[0]
    closed_while_running: list[bool] = []
    started = threading.Event()

    async def stuck(context: Any) -> None:
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            closed_while_running.append(handle.closed)

    running_action = runtime.submit_on(1, stuck)
    waiting_action = runtime.submit_on(1, stuck)
    assert started.wait(5)

    assert runtime.submit_close(1) is True

    for future in (running_action, waiting_action):
        with pytest.raises(ProfileClosed):
            future.result(5)
    wait_until(lambda: runtime.status(1) is None)
    assert closed_while_running == [False]  # cancelled before the browser was closed
    assert handle.closed


def test_closing_the_window_cancels_the_action(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher, headed=True)
    running(runtime, 1)
    started = threading.Event()

    async def stuck(context: Any) -> None:
        started.set()
        await asyncio.Event().wait()

    future = runtime.submit_on(1, stuck)
    assert started.wait(5)
    launcher.handles[0].simulate_closed()

    with pytest.raises(ProfileClosed):
        future.result(5)
    assert runtime.status(1) is None


def test_a_headless_browser_that_crashes_cancels_the_action(make_runtime) -> None:
    launcher = FakeLauncher()
    runtime = make_runtime(launcher)  # headless: a close nobody asked for is a crash
    running(runtime, 1)
    started = threading.Event()

    async def stuck(context: Any) -> None:
        started.set()
        await asyncio.Event().wait()

    future = runtime.submit_on(1, stuck)
    assert started.wait(5)
    launcher.handles[0].simulate_closed()

    with pytest.raises(ProfileClosed):
        future.result(5)
    assert runtime.status(1).state == "failed"


def test_an_error_in_the_action_reaches_the_caller_and_is_logged(
    make_runtime, caplog: pytest.LogCaptureFixture
) -> None:
    runtime = make_runtime(FakeLauncher())
    running(runtime, 7)
    caplog.set_level(logging.ERROR, logger="app.modules.browser_runtime")

    async def broken(context: Any) -> None:
        raise ValueError("không tìm thấy nút")

    with pytest.raises(ValueError, match="không tìm thấy nút"):
        runtime.submit_on(7, broken).result(5)

    assert runtime.status(7).state == "running"
    assert any("profile 7" in r.getMessage() for r in caplog.records)


def test_shutdown_cancels_actions_then_closes_every_browser() -> None:
    launcher = FakeLauncher()
    runtime = BrowserRuntime(launcher, 3, 5)
    runtime.start()
    running(runtime, 1)
    started = threading.Event()

    async def stuck(context: Any) -> None:
        started.set()
        await asyncio.Event().wait()

    future = runtime.submit_on(1, stuck)
    assert started.wait(5)

    begin = time.monotonic()
    runtime.shutdown(timeout_each=0.5)

    assert time.monotonic() - begin < 3
    with pytest.raises(ProfileClosed):
        future.result(1)
    assert launcher.closed == 1


def test_not_running_and_closed_errors_say_which_profile() -> None:
    assert "3" in str(ProfileNotRunning(3)) and ProfileNotRunning(3).profile_id == 3
    assert "3" in str(ProfileClosed(3)) and ProfileClosed(3).profile_id == 3


def test_service_is_where_other_modules_import_from() -> None:
    from app.modules.browser_runtime import runtime, service

    assert service.ProfileNotRunning is runtime.ProfileNotRunning
    assert service.ProfileClosed is runtime.ProfileClosed
    assert callable(service.runtime_of)


# ----- wait_running (Task 14) -----


def test_wait_running_returns_the_state_once_the_browser_is_open(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher(delay=0.3))
    runtime.submit_open(1, "an", ok_prepare())

    state = runtime.wait_running(1, timeout=5)

    assert state.state == "running" and state.actor == "an"


def test_wait_running_raises_the_reason_when_the_open_fails(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher(failures={0: LaunchError("Proxy lỗi: hết hạn")}))
    runtime.submit_open(1, "an", ok_prepare())

    with pytest.raises(LaunchError) as error:
        runtime.wait_running(1, timeout=5)
    assert error.value.message == "Proxy lỗi: hết hạn"


def test_wait_running_without_an_open_is_not_running(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())

    with pytest.raises(ProfileNotRunning):
        runtime.wait_running(1, timeout=5)


def test_wait_running_gives_up_after_its_timeout(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher(delay=3))
    runtime.submit_open(1, "an", ok_prepare())

    begin = time.monotonic()
    with pytest.raises(TimeoutError):
        runtime.wait_running(1, timeout=0.3)
    assert time.monotonic() - begin < 2


def test_wait_running_refuses_to_block_the_runtime_loop(make_runtime) -> None:
    runtime = make_runtime(FakeLauncher())
    running(runtime, 1)

    async def blocks(context: Any) -> None:
        runtime.wait_running(1)

    with pytest.raises(RuntimeError, match="wait_running"):
        runtime.submit_on(1, blocks).result(5)
