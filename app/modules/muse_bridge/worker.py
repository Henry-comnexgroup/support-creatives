"""muse-bridge's background work: a sender thread for queued messages, a tracker for tool-muse jobs.

One Worker per app (app.state.muse_worker). The chat handlers only queue a message id, so a request
or chat's deliver() never waits for a login or for tool-muse. Tests call drain() instead of start().
"""

import logging
import queue
import threading

from fastapi import FastAPI

from app.modules.muse_bridge import service
from app.modules.muse_bridge.client import ToolMuseClient

logger = logging.getLogger(__name__)


class Worker:
    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self.queue: queue.Queue[int | None] = queue.Queue()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []

    def client(self) -> ToolMuseClient:
        settings = self.app.state.settings
        transport = getattr(
            self.app.state, "tool_muse_transport", None
        )  # tests: the in-memory tool-muse
        return ToolMuseClient(settings.tool_muse_url, settings.tool_muse_token, transport=transport)

    def enqueue(self, message_id: int) -> None:
        self.queue.put(message_id)

    # ---------------------------------------------------------- one step each (tests call these)
    def send_one(self, message_id: int) -> None:
        client = self.client()
        try:
            service.send(self.app, message_id, client)
        finally:
            client.close()

    def track_now(self) -> None:
        """One tracking round, in this thread."""
        client = self.client()
        try:
            service.track(self.app, client)
        finally:
            client.close()

    def drain(self) -> None:
        """Send everything queued, in this thread."""
        while True:
            try:
                message_id = self.queue.get_nowait()
            except queue.Empty:
                return
            if message_id is not None:
                self.send_one(message_id)

    # ---------------------------------------------------------- threads (app startup / shutdown)
    def start(self) -> None:
        if self._threads:
            return
        self._threads = [
            threading.Thread(target=self._send_loop, name="muse-bridge-send", daemon=True),
            threading.Thread(target=self._track_loop, name="muse-bridge-track", daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.queue.put(None)

    def _send_loop(self) -> None:
        while not self._stop.is_set():
            message_id = self.queue.get()
            if message_id is None:
                continue
            try:
                self.send_one(message_id)
            except Exception:  # send() reports under the message; this only keeps the thread alive
                logger.exception("muse-bridge: sending message %s failed", message_id)

    def _track_loop(self) -> None:
        """Every SC_TOOL_MUSE_POLL_SECONDS; after a restart it picks up the jobs still open."""
        while not self._stop.wait(self.app.state.settings.tool_muse_poll_seconds):
            try:
                self.track_now()
            except Exception:  # one bad round must not end tracking
                logger.exception("muse-bridge: tracking round failed")


def worker_of(app: FastAPI) -> Worker:
    worker = getattr(app.state, "muse_worker", None)
    if worker is None:
        worker = app.state.muse_worker = Worker(app)
    return worker
