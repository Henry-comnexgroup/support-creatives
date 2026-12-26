"""One password login at a time across the app, starts at least a gap apart (antidetect-audit F3).

Meta held 8 of 10 new Gmail at their first login on the bench, after nine password logins in 17
minutes through one proxy provider. Logins now take turns: one at a time, and each starts at least
SC_LOGIN_MIN_GAP_SECONDS (60, the user's choice) after the one before. Only the password steps take
a turn; a browser already logged in, or saved cookies muse.ai takes, need none.
"""

import contextlib
import threading
import time
from collections.abc import Callable, Iterator


class LoginGate:
    """The turn of password logins. `clock` and `sleep` are swapped in tests."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._clock = clock
        self._sleep = sleep
        self._turn = threading.Lock()  # held for the whole password login
        self._guard = threading.Lock()  # for the fields below
        self._waiting: dict[int, int] = {}  # Gmail id -> logins of it waiting for their turn
        self._last_start: float | None = None

    def waiting(self, gmail_id: int) -> bool:
        """Whether a login of this Gmail waits for its turn."""
        with self._guard:
            return gmail_id in self._waiting

    def would_wait(self, gap: float) -> bool:
        """Whether a login asking now would have to wait (one runs, or the gap is not over)."""
        if self._turn.locked():
            return True
        with self._guard:
            last = self._last_start
        return last is not None and last + gap > self._clock()

    @contextlib.contextmanager
    def turn(self, gmail_id: int, gap: float) -> Iterator[float]:
        """Wait for the turn and hold it for the block; yields the seconds waited."""
        asked = self._clock()
        with self._guard:
            self._waiting[gmail_id] = self._waiting.get(gmail_id, 0) + 1
        try:
            self._turn.acquire()
            try:
                with self._guard:
                    last = self._last_start
                if last is not None and (left := last + gap - self._clock()) > 0:
                    self._sleep(left)
                started = self._clock()
                with self._guard:
                    self._last_start = started
            except BaseException:
                self._turn.release()
                raise
        finally:
            with self._guard:
                left_waiting = self._waiting.get(gmail_id, 1) - 1
                if left_waiting:
                    self._waiting[gmail_id] = left_waiting
                else:
                    self._waiting.pop(gmail_id, None)
        try:
            yield started - asked
        finally:
            self._turn.release()


gate = LoginGate()  # one per process: every app of the process shares the proxy provider
