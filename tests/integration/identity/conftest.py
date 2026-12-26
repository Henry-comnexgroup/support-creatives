"""Helpers shared by the identity integration tests."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest


class FakeClock:
    def __init__(self, start: datetime) -> None:
        self.current = start

    def __call__(self) -> datetime:
        return self.current

    def advance(self, **delta: float) -> None:
        self.current += timedelta(**delta)


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    clock = FakeClock(datetime(2026, 12, 24, 8, 0, tzinfo=UTC))
    monkeypatch.setattr("app.modules.identity.clock.now", clock)
    return clock


ClockFactory = Callable[[], FakeClock]
