"""Start and stop a recording on a profile's running browser; what the pages ask about it.

Recordings live in memory (like the browser states); the files are the lasting result. The
manager never starts the browser runtime: with no runtime there is nothing to record.
"""

import asyncio
import contextlib
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI

from app.modules.browser_runtime.runtime import BrowserRuntime, ProfileClosed, ProfileNotRunning
from app.modules.sniffing import store
from app.modules.sniffing.session import SniffSession

NOT_RUNNING = "Trình duyệt chưa chạy, mở trình duyệt trước"
ALREADY = "Đang sniff rồi"
STOP_TIMEOUT = 20.0
ATTACH_TIMEOUT = 20.0
_create_lock = threading.Lock()


class SniffError(Exception):
    """A refusal with a message for the user (Vietnamese)."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True)
class SniffInfo:
    recording: bool
    name: str
    entries: int
    ws_frames: int
    bytes: int
    dropped: int
    reason: str | None  # why it ended; None while recording


class SniffManager:
    def __init__(self, app: FastAPI) -> None:
        self._app = app
        self._lock = threading.Lock()
        self._sessions: dict[int, SniffSession] = {}
        self._loops: dict[int, asyncio.AbstractEventLoop] = {}  # the runtime loop each runs on
        self._stopping: set[asyncio.Future[None]] = set()
        self._closers: dict[int, tuple[Any, Any]] = {}  # (context, its close listener)
        self._last: dict[int, SniffInfo] = {}

    # ----- helpers -----

    def _runtime(self) -> BrowserRuntime | None:
        return getattr(self._app.state, "browser_runtime", None)

    def _root(self) -> Path:
        return self._app.state.settings.data_dir

    @staticmethod
    def _info(session: SniffSession) -> SniffInfo:
        stats = session.stats
        return SniffInfo(
            stats.recording,
            session.path.name,
            stats.entries,
            stats.ws_frames,
            stats.bytes,
            stats.dropped,
            stats.reason if not stats.recording else None,
        )

    def _finished(self, profile_id: int, session: SniffSession, reason: str) -> None:
        # runs on the runtime loop, when the file has been closed
        with self._lock:
            if self._sessions.get(profile_id) is session:
                del self._sessions[profile_id]
                self._loops.pop(profile_id, None)
                closer = self._closers.pop(profile_id, None)
                if closer is not None:
                    with contextlib.suppress(Exception):  # the context may be closed already
                        closer[0].remove_listener("close", closer[1])
                self._last[profile_id] = self._info(session)

    # ----- the calls -----

    def start(self, profile_id: int, profile_name: str, actor: str) -> SniffInfo:
        runtime = self._runtime()
        if runtime is None:
            raise SniffError(NOT_RUNNING)
        settings = self._app.state.settings
        with self._lock:
            if profile_id in self._sessions:
                raise SniffError(ALREADY)
            path = store.new_path(settings.data_dir, profile_id, datetime.now())
            session = SniffSession(
                path,
                profile_id=profile_id,
                profile_name=profile_name,
                started_by=actor,
                max_body_bytes=settings.sniff_max_body_kb * 1024,
                max_file_bytes=settings.sniff_max_file_mb * 1024 * 1024,
                queue_max=settings.sniff_queue_max,
                on_finish=lambda reason: self._finished(profile_id, session, reason),
            )
            self._sessions[profile_id] = session
            self._last.pop(profile_id, None)
        try:
            runtime.submit_on(
                profile_id, lambda context: self._attach(profile_id, context, session)
            ).result(ATTACH_TIMEOUT)
        except BaseException as error:
            with self._lock:
                self._sessions.pop(profile_id, None)
                self._loops.pop(profile_id, None)
            path.unlink(missing_ok=True)
            if isinstance(error, ProfileNotRunning | ProfileClosed):
                raise SniffError(NOT_RUNNING) from None
            raise SniffError("Không bắt đầu sniff được, xem log của app") from error
        return self._info(session)

    async def _attach(self, profile_id: int, context: Any, session: SniffSession) -> None:
        """Runs on the runtime loop through `submit_on`."""
        loop = asyncio.get_running_loop()
        await session.start(context)
        with self._lock:
            self._loops[profile_id] = loop

        # The browser closed (by us or by the user): close the file with what was recorded.
        def on_close(*_: Any) -> None:
            task = asyncio.ensure_future(session.stop("browser-closed"))
            self._stopping.add(task)
            task.add_done_callback(self._stopping.discard)

        context.on("close", on_close)
        with self._lock:
            self._closers[profile_id] = (context, on_close)

    def _run_stop(self, profile_id: int, session: SniffSession, reason: str) -> None:
        with self._lock:
            loop = self._loops.get(profile_id)
        if loop is None or loop.is_closed():
            return
        asyncio.run_coroutine_threadsafe(session.stop(reason), loop).result(STOP_TIMEOUT)

    def stop(self, profile_id: int) -> SniffInfo:
        with self._lock:
            session = self._sessions.get(profile_id)
        if session is None:
            raise SniffError("Không có sniff nào đang chạy")
        self._run_stop(profile_id, session, "user")
        return self._last.get(profile_id) or self._info(session)

    def info(self, profile_id: int) -> SniffInfo | None:
        """The recording in progress, else the last one that ended since the app started."""
        with self._lock:
            session = self._sessions.get(profile_id)
            return self._info(session) if session is not None else self._last.get(profile_id)

    def recording_ids(self) -> set[int]:
        with self._lock:
            return set(self._sessions)

    def shutdown(self) -> None:
        """Close every file before the browsers go (registered ahead of the runtime's hook)."""
        with self._lock:
            sessions = list(self._sessions.items())
        for profile_id, session in sessions:
            with contextlib.suppress(Exception):
                self._run_stop(profile_id, session, "app-stop")


def manager_of(app: FastAPI) -> SniffManager:
    """The app's manager, created on first use. Its shutdown hook runs before the runtime's."""
    with _create_lock:
        manager = getattr(app.state, "sniff_manager", None)
        if manager is None:
            manager = SniffManager(app)
            app.state.sniff_manager = manager
            app.state.shutdown_hooks.insert(0, manager.shutdown)
        return manager


def peek(app: FastAPI, profile_id: int) -> SniffInfo | None:
    """The recording of a profile, without creating the manager."""
    manager = getattr(app.state, "sniff_manager", None)
    return manager.info(profile_id) if manager is not None else None
