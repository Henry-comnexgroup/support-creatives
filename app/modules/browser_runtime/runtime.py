"""Background thread that owns the browsers: states, concurrency, timeout, auto-close, shutdown.

Routes (and `service`) call the thread-safe methods; everything that touches a `Handle` runs on the
runtime's own asyncio loop. Options (which hold the proxy password) are never logged.

Later modules run their own work on a running browser with `submit_on` (D20): one action at a time
per profile, cancelled when the browser closes.
"""

import asyncio
import logging
import threading
import time
from collections.abc import Awaitable, Callable, Coroutine
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Literal

from app.modules.browser_runtime.launcher import Handle, Launcher, LaunchError

if TYPE_CHECKING:
    from app.modules.browser_runtime.display import StreamDisplays

logger = logging.getLogger(__name__)

State = Literal["starting", "running", "stopping", "failed"]
_BUSY: tuple[State, ...] = ("starting", "running", "stopping")
_QUERY_TIMEOUT = 10.0


@dataclass(frozen=True)
class PreparedOpen:
    """What `prepare` returns: launch options, and whether the machine's own IP is used (D19)."""

    options: dict
    direct: bool = False


@dataclass(frozen=True)
class RunState:
    state: State
    reason: str | None
    since: datetime
    actor: str | None
    direct: bool = False


Prepare = Callable[[], Awaitable[PreparedOpen]]
OnOpened = Callable[[], Awaitable[None]]


class ProfileNotRunning(Exception):  # noqa: N818 - the name the spec gives the contract
    """The profile has no running browser (never opened, still opening, failed or closed)."""

    def __init__(self, profile_id: int) -> None:
        super().__init__(f"Trình duyệt của profile {profile_id} không chạy")
        self.profile_id = profile_id


class ProfileClosed(Exception):  # noqa: N818 - the name the spec gives the contract
    """The browser closed (Tắt, its window, app shutdown) while the action ran or waited."""

    def __init__(self, profile_id: int) -> None:
        super().__init__(f"Trình duyệt của profile {profile_id} đã tắt khi việc đang chạy")
        self.profile_id = profile_id


def _now() -> datetime:
    return datetime.now(UTC)


NO_RAM_HINT = "Có thể máy không đủ RAM."
CRASHED = f"Trình duyệt dừng đột ngột. {NO_RAM_HINT}"
_STOPPED_MARKERS = (
    "has been closed",
    "target closed",
    "target page, context or browser has been closed",
    "browser closed",
    "browser process",
    "process exited",
    "killed",
    "crashed",
    "connection closed",
)


def _with_ram_hint(message: str) -> str:
    """A launch failure that says the process was stopped may be an out-of-memory kill."""
    lowered = message.lower()
    if NO_RAM_HINT in message or not any(marker in lowered for marker in _STOPPED_MARKERS):
        return message
    return f"{message.rstrip('. ')}. {NO_RAM_HINT}"


def _seconds(value: float) -> str:
    return f"{value:g}"


class BrowserRuntime:
    def __init__(
        self,
        launcher: Launcher,
        concurrency: int,
        timeout: float,
        display_mode: str = "headless",
        displays: "StreamDisplays | None" = None,
    ) -> None:
        self._launcher = launcher
        self._concurrency = max(1, concurrency)
        self._timeout = timeout
        self._display_mode = display_mode
        self._displays = displays  # D37: the virtual screens of "stream"; None otherwise
        # a person can close a window (D20), also one seen through the stream (D37)
        self._headed = display_mode in ("window", "stream")
        self._lock = threading.Lock()
        self._states: dict[int, RunState] = {}
        self._handles: dict[int, Handle] = {}
        self._tasks: set[asyncio.Task] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._semaphore = asyncio.Semaphore(1)  # replaced inside the loop thread by _startup
        self._accepting = False
        self._close_timeout = 10.0
        # Loop thread only: actions per profile, their locks, the ones a close cancelled.
        self._action_tasks: dict[int, set[asyncio.Task]] = {}
        self._action_locks: dict[int, asyncio.Lock] = {}
        self._closing_actions: set[asyncio.Task] = set()

    # ----- life cycle -----

    def start(self) -> None:
        if self._thread is not None:
            return
        loop = asyncio.new_event_loop()
        ready = threading.Event()

        def run() -> None:
            asyncio.set_event_loop(loop)
            loop.call_soon(ready.set)
            try:
                loop.run_forever()
            finally:
                try:
                    loop.run_until_complete(loop.shutdown_asyncgens())
                finally:
                    loop.close()

        thread = threading.Thread(target=run, name="browser-runtime", daemon=True)
        thread.start()
        ready.wait()
        self._loop, self._thread = loop, thread
        try:
            self._submit(self._startup()).result()
        except BaseException:
            self._stop_loop()
            raise
        self._accepting = True

    async def _startup(self) -> None:
        self._semaphore = asyncio.Semaphore(self._concurrency)
        await self._launcher.start()

    def shutdown(self, timeout_each: float = 10) -> None:
        """Close every browser (each within `timeout_each`), stop the launcher, stop the thread."""
        if self._thread is None:
            return
        self._accepting = False
        try:
            self._submit(self._shutdown(timeout_each)).result()
        finally:
            self._stop_loop()

    async def _shutdown(self, timeout_each: float) -> None:
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.gather(*(self._cancel_actions(pid) for pid in list(self._action_tasks)))
        with self._lock:
            handles = list(self._handles.items())
        await asyncio.gather(*(self._close_handle(pid, h, timeout_each) for pid, h in handles))
        with self._lock:
            self._states.clear()
            self._handles.clear()
        if self._displays is not None:
            await asyncio.to_thread(self._displays.stop_all)
        try:
            await self._launcher.stop()
        except Exception:
            logger.exception("Launcher stop failed")

    def _stop_loop(self) -> None:
        loop, thread = self._loop, self._thread
        self._loop = self._thread = None
        if loop is not None:
            loop.call_soon_threadsafe(loop.stop)
        if thread is not None:
            thread.join()

    def _submit(self, coro: Coroutine[Any, Any, Any]) -> Future:
        if self._loop is None:
            coro.close()
            raise RuntimeError("BrowserRuntime is not running")
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    # ----- open -----

    def submit_open(
        self,
        profile_id: int,
        actor: str | None,
        prepare: Prepare,
        on_opened: OnOpened | None = None,
    ) -> bool:
        """Start opening in the background. False (state untouched) if the profile is busy."""
        with self._lock:
            current = self._states.get(profile_id)
            if not self._accepting or (current is not None and current.state in _BUSY):
                return False
            self._states[profile_id] = RunState("starting", None, _now(), actor)
        self._submit(self._track(self._open(profile_id, actor, prepare, on_opened)))
        return True

    async def _track(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.ensure_future(coro)
        self._tasks.add(task)
        try:
            await task
        except asyncio.CancelledError:
            pass
        finally:
            self._tasks.discard(task)

    async def _open(
        self, profile_id: int, actor: str | None, prepare: Prepare, on_opened: OnOpened | None
    ) -> None:
        handle: Handle | None = None
        try:
            async with self._semaphore:
                async with asyncio.timeout(self._timeout):
                    prepared = await prepare()
                    options = prepared.options
                    if self._displays is not None:  # D37: the browser draws on its own screen
                        screen = await asyncio.to_thread(self._displays.start, profile_id)
                        options = {**options, "virtual_display": screen}
                    handle = await self._launcher.launch(options)
            if on_opened is not None:
                await on_opened()
        except asyncio.CancelledError:
            await self._discard(handle, profile_id)
            with self._lock:
                self._states.pop(profile_id, None)
            raise
        except TimeoutError:
            await self._discard(handle, profile_id)
            self._fail(profile_id, actor, f"Mở trình duyệt quá {_seconds(self._timeout)} giây")
        except LaunchError as error:
            await self._discard(handle, profile_id)
            self._fail(profile_id, actor, _with_ram_hint(error.message))
        except Exception:
            await self._discard(handle, profile_id)
            logger.exception("Unexpected error while opening browser for profile %s", profile_id)
            self._fail(profile_id, actor, "Lỗi không mong đợi khi mở trình duyệt")
        else:
            opened = handle
            with self._lock:
                self._handles[profile_id] = opened
                self._states[profile_id] = RunState("running", None, _now(), actor, prepared.direct)
            opened.on_closed(lambda: self._on_browser_closed(profile_id, opened))

    async def _discard(self, handle: Handle | None, profile_id: int) -> None:
        try:
            if handle is not None:
                await asyncio.wait_for(handle.close(), self._close_timeout)
        except Exception:
            logger.warning("Could not close a browser after a failed open")
        finally:
            await self._stop_screen(profile_id)

    async def _stop_screen(self, profile_id: int) -> None:
        """D37: the virtual screen goes with its browser (Camoucat never stops it)."""
        if self._displays is None:
            return
        try:
            await asyncio.to_thread(self._displays.stop, profile_id)
        except Exception:
            logger.exception("Stopping the stream screen of profile %s failed", profile_id)

    def stream_port(self, profile_id: int) -> int | None:
        """D37: the local x11vnc port of a running stream browser, else None."""
        if self._displays is None:
            return None
        with self._lock:
            state = self._states.get(profile_id)
        if state is None or state.state != "running":
            return None
        return self._displays.port(profile_id)

    def _fail(self, profile_id: int, actor: str | None, reason: str) -> None:
        with self._lock:
            self._states[profile_id] = RunState("failed", reason, _now(), actor)

    def _on_browser_closed(self, profile_id: int, handle: Handle) -> None:
        with self._lock:
            state = self._states.get(profile_id)
            if (
                self._handles.get(profile_id) is not handle
                or state is None
                or state.state != "running"
            ):
                return  # closed by us (stopping) or already replaced
            del self._handles[profile_id]
            if self._headed:
                del self._states[profile_id]
            else:  # nobody can click a window that is not there: it crashed, maybe out of memory
                self._states[profile_id] = RunState("failed", CRASHED, _now(), state.actor)
        if self._headed:
            logger.warning("Browser of profile %s was closed from its window", profile_id)
        else:
            logger.warning("Browser of profile %s stopped unexpectedly", profile_id)
        loop = self._loop
        if loop is not None:  # may be called from any thread
            asyncio.run_coroutine_threadsafe(self._cancel_actions(profile_id), loop)
            asyncio.run_coroutine_threadsafe(self._stop_screen(profile_id), loop)

    # ----- close -----

    def submit_close(self, profile_id: int) -> bool:
        with self._lock:
            state = self._states.get(profile_id)
            handle = self._handles.get(profile_id)
            if state is None or state.state != "running" or handle is None:
                return False
            self._states[profile_id] = RunState("stopping", None, _now(), state.actor, state.direct)
        self._submit(self._close_and_forget(profile_id, handle))
        return True

    async def _close_and_forget(self, profile_id: int, handle: Handle) -> None:
        await self._cancel_actions(profile_id)
        await self._close_handle(profile_id, handle, self._close_timeout)
        await self._stop_screen(profile_id)
        with self._lock:
            if self._handles.get(profile_id) is handle:
                del self._handles[profile_id]
                self._states.pop(profile_id, None)

    async def _close_handle(self, profile_id: int, handle: Handle, timeout: float) -> None:
        try:
            await asyncio.wait_for(handle.close(), timeout)
        except TimeoutError:
            logger.warning(
                "Browser of profile %s did not close within %s s", profile_id, _seconds(timeout)
            )
        except Exception:
            logger.exception("Closing browser of profile %s failed", profile_id)

    # ----- actions of other modules (D20) -----

    def submit_on[T](
        self, profile_id: int, action: Callable[[Any], Awaitable[T]], timeout: float = 120
    ) -> Future[T]:
        """Run `action(context)` on the running browser of `profile_id`; the result comes back
        through the returned Future.

        One action at a time per profile (the wait counts towards `timeout`). Past `timeout`:
        `TimeoutError`, the browser stays open. The browser closing: `ProfileClosed`.
        Raises `ProfileNotRunning` at once when the profile has no running browser.
        """
        handle = self._running_handle(profile_id)
        if handle is None or self._loop is None or not self._accepting:
            raise ProfileNotRunning(profile_id)
        return self._submit(self._run_action(profile_id, handle, action, timeout))

    def wait_running(self, profile_id: int, timeout: float = 90, poll: float = 0.2) -> RunState:
        """Block until the profile's browser is running and return its state.

        The open failed: `LaunchError` with the reason the row shows. Nobody opened it (or it is
        closing): `ProfileNotRunning`. Past `timeout`: `TimeoutError`. Call it from the module's own
        thread, never from inside an action (that would block the runtime loop).
        """
        if self._thread is not None and threading.current_thread() is self._thread:
            raise RuntimeError(
                "wait_running blocks: call it outside the runtime loop, not in an action"
            )
        deadline = time.monotonic() + timeout
        while True:
            state = self.status(profile_id)
            if state is None or state.state == "stopping":
                raise ProfileNotRunning(profile_id)
            if state.state == "running":
                return state
            if state.state == "failed":
                raise LaunchError(state.reason or "Không mở được trình duyệt")
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    f"Trình duyệt của profile {profile_id} chưa chạy sau {_seconds(timeout)} giây"
                )
            time.sleep(poll)

    async def _run_action[T](
        self,
        profile_id: int,
        handle: Handle,
        action: Callable[[Any], Awaitable[T]],
        timeout: float,
    ) -> T:
        task = asyncio.current_task()
        if task is None:  # pragma: no cover - run_coroutine_threadsafe always wraps it in a task
            raise RuntimeError("an action must run inside a task")
        self._action_tasks.setdefault(profile_id, set()).add(task)
        try:
            async with asyncio.timeout(timeout):
                lock = self._action_locks.setdefault(profile_id, asyncio.Lock())
                async with lock:
                    if self._running_handle(profile_id) is not handle:
                        raise ProfileClosed(profile_id)
                    return await action(handle.context)
        except asyncio.CancelledError:
            if task in self._closing_actions:
                raise ProfileClosed(profile_id) from None
            raise
        except (TimeoutError, ProfileClosed):
            raise
        except Exception as error:
            if self._running_handle(profile_id) is not handle:  # it failed because the browser went
                raise ProfileClosed(profile_id) from error
            logger.exception("Action on browser of profile %s failed", profile_id)
            raise
        finally:
            tasks = self._action_tasks.get(profile_id)
            if tasks is not None:
                tasks.discard(task)
                if not tasks:
                    del self._action_tasks[profile_id]
            self._closing_actions.discard(task)

    async def _cancel_actions(self, profile_id: int) -> None:
        """Cancel the running and waiting actions of a profile and wait for them to stop."""
        tasks = set(self._action_tasks.get(profile_id, ()))
        for task in tasks:
            self._closing_actions.add(task)
            task.cancel()
        if tasks:
            await asyncio.wait(tasks, timeout=self._close_timeout)
        self._action_locks.pop(profile_id, None)

    # ----- queries -----

    def status(self, profile_id: int) -> RunState | None:
        with self._lock:
            return self._states.get(profile_id)

    def running_ids(self) -> set[int]:
        with self._lock:
            return {pid for pid, s in self._states.items() if s.state == "running"}

    def _running_handle(self, profile_id: int) -> Handle | None:
        with self._lock:
            state = self._states.get(profile_id)
            if state is None or state.state != "running":
                return None
            return self._handles.get(profile_id)

    def _query(self, profile_id: int, call: Callable[[Handle], Awaitable[Any]]) -> Any | None:
        handle = self._running_handle(profile_id)
        if handle is None or self._loop is None:
            return None

        async def run() -> Any:
            return await call(handle)

        try:
            return self._submit(run()).result(_QUERY_TIMEOUT)
        except Exception:
            logger.warning("Query on browser of profile %s failed", profile_id, exc_info=True)
            return None

    def screenshot(self, profile_id: int) -> bytes | None:
        return self._query(profile_id, lambda h: h.screenshot())

    def page_info(self, profile_id: int) -> tuple[str, str] | None:
        async def info(handle: Handle) -> tuple[str, str]:
            return handle.current_page_info()

        return self._query(profile_id, info)
