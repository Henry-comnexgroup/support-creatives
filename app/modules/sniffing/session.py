"""One recording: listens to a browser context and writes every request to a JSON Lines file.

WebSockets opened while recording also get a line per frame sent or received, and one when they
close or fail. A WebSocket opened before the start is not reported by Playwright, so it has none.

Runs on the browser runtime's event loop. Listeners only note what happened; the slow parts
(headers, body) run in small tasks and finished entries go through a bounded queue to one writer
task, so a busy page never waits for the disk. A full queue drops the entry and counts it.
"""

import asyncio
import contextlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.modules.sniffing import entry as entries

logger = logging.getLogger(__name__)

FORMAT_VERSION = 2  # 2: WebSocket frame lines (ws_frame, ws_close, ws_error)
SETTLE_SECONDS = 5.0  # how long `stop` waits for requests that are still in flight


@dataclass
class _Pending:
    entry_id: int
    started_at: datetime
    t0: float
    redirected_from: int | None
    response: Any = None


@dataclass
class Stats:
    entries: int = 0  # `entry` lines
    ws_frames: int = 0  # `ws_frame` lines
    bytes: int = 0
    dropped: int = 0
    recording: bool = True
    reason: str | None = None


@dataclass
class _State:
    pending: dict[Any, _Pending] = field(default_factory=dict)
    ids: dict[Any, int] = field(
        default_factory=dict
    )  # finished 3xx requests, until the redirect starts
    tasks: set[asyncio.Future[None]] = field(default_factory=set)
    next_id: int = 1


class SniffSession:
    def __init__(
        self,
        path: Path,
        *,
        profile_id: int,
        profile_name: str,
        started_by: str,
        max_body_bytes: int,
        max_file_bytes: int,
        queue_max: int,
        on_finish: Callable[[str], None] | None = None,
        settle_seconds: float = SETTLE_SECONDS,
    ) -> None:
        self.path = path
        self.profile_id = profile_id
        self.profile_name = profile_name
        self.started_by = started_by
        self.max_body = max_body_bytes
        self.max_file = max_file_bytes
        self.stats = Stats()
        self._queue: asyncio.Queue[dict | None] = asyncio.Queue(maxsize=queue_max)
        self._on_finish = on_finish
        self._settle = settle_seconds
        self._state = _State()
        self._context: Any = None
        self._file: Any = None
        self._writer: asyncio.Task[None] | None = None
        self._closing = False
        self._stop_task: asyncio.Task[None] | None = None
        self._handlers: dict[str, Callable[..., None]] = {}
        self._pages: list[Any] = []
        self._sockets: list[tuple[Any, dict[str, Callable[..., None]]]] = []

    # ----- start / stop -----

    async def start(self, context: Any) -> None:
        self._context = context
        self._file = self.path.open("w", encoding="utf-8", newline="\n")
        self._write(
            {
                "type": "meta",
                "version": FORMAT_VERSION,
                "profile_id": self.profile_id,
                "profile_name": self.profile_name,
                "started_at": entries.iso(datetime.now(UTC)),
                "started_by": self.started_by,
                "options": {"max_body_bytes": self.max_body, "max_file_bytes": self.max_file},
            }
        )
        self._writer = asyncio.ensure_future(self._write_loop())
        self._handlers = {
            "request": self._on_request,
            "response": self._on_response,
            "requestfinished": self._on_finished,
            "requestfailed": self._on_failed,
            "page": self._watch_page,  # Firefox reports WebSockets per page, not on the context
        }
        try:
            for name, handler in self._handlers.items():
                context.on(name, handler)
            for page in list(getattr(context, "pages", [])):
                self._watch_page(page)
        except BaseException:  # leave nothing open: the caller deletes the file
            self._detach()
            self._writer.cancel()
            self._file.close()
            self.stats.recording = False
            raise

    async def stop(self, reason: str = "user") -> None:
        """Stop recording and close the file. Safe to call more than once."""
        if self._stop_task is None:
            self._stop_task = asyncio.ensure_future(self._stop(reason))
        await asyncio.shield(self._stop_task)

    async def _stop(self, reason: str) -> None:
        self.stats.reason = reason
        self._closing = True  # no new requests; the finish listeners stay to settle in-flight ones
        await self._settle_in_flight()
        self._detach()
        for request, pending in list(self._state.pending.items()):
            self._enqueue(self._incomplete(request, pending))
        self._state.pending.clear()
        self._state.ids.clear()
        await self._queue.put(None)
        if self._writer is not None:
            await self._writer
        self._write(
            {
                "type": "end",
                "stopped_at": entries.iso(datetime.now(UTC)),
                "reason": reason,
                "entries": self.stats.entries,
                "ws_frames": self.stats.ws_frames,
                "dropped": self.stats.dropped,
            }
        )
        self._file.close()
        self.stats.recording = False
        if self._on_finish is not None:
            self._on_finish(reason)

    async def _settle_in_flight(self) -> None:
        deadline = time.monotonic() + self._settle
        while (self._state.pending or self._state.tasks) and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        for task in list(self._state.tasks):
            task.cancel()

    def _detach(self) -> None:
        for name, handler in self._handlers.items():
            with contextlib.suppress(Exception):  # the context may be closed already
                self._context.remove_listener(name, handler)
        self._handlers = {}
        for page in self._pages:
            with contextlib.suppress(Exception):
                page.remove_listener("websocket", self._on_websocket)
        self._pages = []
        for websocket, handlers in self._sockets:
            for name, handler in handlers.items():
                with contextlib.suppress(Exception):  # the page may be closed already
                    websocket.remove_listener(name, handler)
        self._sockets = []

    # ----- listeners (synchronous, quick) -----

    def _watch_page(self, page: Any) -> None:
        if self._closing:
            return
        self._pages.append(page)
        page.on("websocket", self._on_websocket)

    def _on_request(self, request: Any) -> None:
        if self._closing:
            return
        parent = None
        with contextlib.suppress(Exception):
            if request.redirected_from:
                # the redirect may start before the 302 itself has been written
                parent = self._state.ids.pop(request.redirected_from, None)
        self._state.pending[request] = _Pending(
            self._state.next_id, datetime.now(UTC), time.monotonic(), parent
        )
        self._state.ids[request] = self._state.next_id
        self._state.next_id += 1

    def _on_response(self, response: Any) -> None:
        pending = self._state.pending.get(self._request_of(response))
        if pending is not None:
            pending.response = response

    @staticmethod
    def _request_of(response: Any) -> Any:
        with contextlib.suppress(Exception):
            return response.request
        return None

    def _on_finished(self, request: Any) -> None:
        self._spawn(self._finish(request, failure=None))

    def _on_failed(self, request: Any) -> None:
        self._spawn(self._finish(request, failure=_failure_text(request)))

    def _on_websocket(self, websocket: Any) -> None:
        if self._closing:
            return
        entry_id = self._state.next_id
        self._state.next_id += 1
        self._enqueue(
            entries.build_entry(
                entry_id,
                started_at=datetime.now(UTC),
                duration_ms=None,
                method="GET",
                url=str(websocket.url),
                resource_type="websocket",
                frame_url=None,
                request_headers={},
                post_data=None,
                response_status=None,
                limit=self.max_body,
            )
        )
        self._watch_socket(websocket, entry_id)

    def _watch_socket(self, websocket: Any, ws_id: int) -> None:
        """Record the frames, error and close of one WebSocket until the recording stops."""

        def frame(direction: str) -> Callable[[Any], None]:
            def on_frame(payload: Any) -> None:
                if not self._closing:
                    now = datetime.now(UTC)
                    self._enqueue(entries.frame_line(ws_id, direction, payload, now, self.max_body))

            return on_frame

        def on_error(error: Any = None) -> None:
            if not self._closing:
                self._enqueue(entries.ws_error_line(ws_id, datetime.now(UTC), str(error)))

        def on_close(*_: Any) -> None:
            if not self._closing:
                self._enqueue(entries.ws_close_line(ws_id, datetime.now(UTC)))

        handlers = {
            "framesent": frame("sent"),
            "framereceived": frame("received"),
            "socketerror": on_error,
            "close": on_close,
        }
        self._sockets.append((websocket, handlers))
        try:
            for name, handler in handlers.items():
                websocket.on(name, handler)
        except Exception:  # its page went away: keep the open line, skip the frames
            logger.warning("Cannot follow a WebSocket's frames (profile %s)", self.profile_id)

    def _spawn(self, coro: Any) -> None:
        task = asyncio.ensure_future(coro)
        self._state.tasks.add(task)
        task.add_done_callback(self._state.tasks.discard)

    # ----- one finished request -----

    async def _finish(self, request: Any, *, failure: str | None) -> None:
        pending = self._state.pending.pop(request, None)
        if pending is None:
            return  # started before recording, or already settled
        try:
            built = await self._build(request, pending, failure)
        except Exception:  # one odd request must not stop the recording
            logger.exception("Cannot record a request (profile %s)", self.profile_id)
            self.stats.dropped += 1
            return
        if not (built["response"] and 300 <= built["response"]["status"] < 400):
            self._state.ids.pop(request, None)  # a 302 stays until its redirect has started
        self._enqueue(built)

    async def _build(self, request: Any, pending: _Pending, failure: str | None) -> dict:
        response = pending.response
        if response is None:
            with contextlib.suppress(Exception):
                response = await request.response()
        request_headers = await _headers(request, "all_headers")
        status = headers = raw = None
        fetched = True
        if response is not None:
            status = response.status
            headers = entries.lower_headers(await _headers(response, "all_headers"))
            policy = entries.body_policy(
                entries.mime_of(headers), entries.size_of(headers), self.max_body
            )
            fetched = policy == "text" and not 300 <= status < 400
            if fetched:
                with contextlib.suppress(Exception):  # cancelled response, page closed
                    raw = await response.body()
        return entries.build_entry(
            pending.entry_id,
            started_at=pending.started_at,
            duration_ms=int((time.monotonic() - pending.t0) * 1000),
            method=request.method,
            url=request.url,
            resource_type=request.resource_type,
            frame_url=_frame_url(request),
            request_headers=request_headers,
            post_data=_post_data(request),
            response_status=status,
            response_status_text=getattr(response, "status_text", "")
            if response is not None
            else "",
            response_headers=headers,
            response_raw=raw,
            body_fetched=fetched,
            redirected_from=pending.redirected_from,
            failure=failure,
            limit=self.max_body,
        )

    def _incomplete(self, request: Any, pending: _Pending) -> dict:
        response = pending.response
        return entries.build_entry(
            pending.entry_id,
            started_at=pending.started_at,
            duration_ms=int((time.monotonic() - pending.t0) * 1000),
            method=request.method,
            url=request.url,
            resource_type=request.resource_type,
            frame_url=_frame_url(request),
            request_headers=_safe_headers(request),
            post_data=_post_data(request),
            response_status=response.status if response is not None else None,
            response_headers=_safe_headers(response) if response is not None else None,
            body_fetched=False,
            redirected_from=pending.redirected_from,
            failure="incomplete",
            limit=self.max_body,
        )

    # ----- the file -----

    def _enqueue(self, item: dict) -> None:
        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull:
            self.stats.dropped += 1

    async def _write_loop(self) -> None:
        while (item := await self._queue.get()) is not None:
            self._write(item)
            kind = item.get("type")
            if kind == "entry":
                self.stats.entries += 1
            elif kind == "ws_frame":
                self.stats.ws_frames += 1
            if self.stats.bytes > self.max_file and self._stop_task is None:
                self._stop_task = asyncio.ensure_future(self._stop("size"))
                self._stop_task.add_done_callback(lambda task: task.exception())

    def _write(self, item: dict) -> None:
        line = json.dumps(item, ensure_ascii=False) + "\n"
        self._file.write(line)
        self._file.flush()
        self.stats.bytes += len(line.encode("utf-8"))


def _failure_text(request: Any) -> str:
    with contextlib.suppress(Exception):
        failure = request.failure
        return str(failure() if callable(failure) else failure) if failure else "failed"
    return "failed"


async def _headers(item: Any, method: str) -> dict[str, str]:
    """All headers (raw ones included) of a request or response; the plain ones if that fails."""
    with contextlib.suppress(Exception):
        return await getattr(item, method)()
    return _safe_headers(item)


def _safe_headers(item: Any) -> dict[str, str]:
    with contextlib.suppress(Exception):
        return dict(item.headers)
    return {}


def _frame_url(request: Any) -> str | None:
    with contextlib.suppress(Exception):  # requests of workers have no frame
        return request.frame.url
    return None


def _post_data(request: Any) -> bytes | str | None:
    with contextlib.suppress(Exception):
        return request.post_data_buffer
    return None
