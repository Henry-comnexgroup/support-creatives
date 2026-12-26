"""antidetect-audit T14: one password login at a time, starts at least the gap apart."""

import threading
import time

from app.modules.muse_login.pacing import LoginGate


class Clock:
    """A clock that moves only when the gate sleeps (or the test says so)."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


def test_the_first_login_goes_at_once() -> None:
    clock = Clock()
    gate = LoginGate(clock=clock, sleep=clock.sleep)

    with gate.turn(1, gap=60) as waited:
        assert waited == 0

    assert clock.slept == []


def test_the_next_login_waits_for_the_rest_of_the_gap() -> None:
    clock = Clock()
    gate = LoginGate(clock=clock, sleep=clock.sleep)
    with gate.turn(1, gap=60):
        clock.now += 15  # the first login took 15 s

    with gate.turn(2, gap=60) as waited:
        pass

    assert clock.slept == [45]
    assert waited == 45


def test_no_wait_once_the_gap_has_passed_or_with_no_gap() -> None:
    clock = Clock()
    gate = LoginGate(clock=clock, sleep=clock.sleep)
    with gate.turn(1, gap=60):
        pass
    clock.now += 61
    with gate.turn(2, gap=60):
        pass
    with gate.turn(3, gap=0):
        pass

    assert clock.slept == []


def test_would_wait_says_whether_a_login_now_would_have_to_wait() -> None:
    clock = Clock()
    gate = LoginGate(clock=clock, sleep=clock.sleep)
    assert gate.would_wait(60) is False
    with gate.turn(1, gap=60):
        assert gate.would_wait(60) is True  # one is running
    assert gate.would_wait(60) is True  # within the gap
    clock.now += 60
    assert gate.would_wait(60) is False


def test_only_one_login_at_a_time_and_the_waiting_gmail_is_known() -> None:
    gate = LoginGate()
    inside = threading.Event()
    release = threading.Event()
    order: list[str] = []

    def first() -> None:
        with gate.turn(1, gap=0):
            order.append("first in")
            inside.set()
            release.wait(5)
            order.append("first out")

    def second() -> None:
        with gate.turn(2, gap=0):
            order.append("second in")

    one = threading.Thread(target=first)
    one.start()
    inside.wait(5)
    two = threading.Thread(target=second)
    two.start()
    deadline = time.monotonic() + 5
    while not gate.waiting(2) and time.monotonic() < deadline:
        time.sleep(0.01)

    assert gate.waiting(2) is True and gate.waiting(1) is False
    release.set()
    one.join(5)
    two.join(5)
    assert order == ["first in", "first out", "second in"]
    assert gate.waiting(2) is False


def test_a_failed_login_still_gives_the_turn_back() -> None:
    clock = Clock()
    gate = LoginGate(clock=clock, sleep=clock.sleep)
    try:
        with gate.turn(1, gap=0):
            raise RuntimeError("boom")
    except RuntimeError:
        pass

    with gate.turn(2, gap=0) as waited:
        assert waited == 0
