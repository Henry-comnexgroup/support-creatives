"""antidetect-audit T14: password logins take turns across the app, starts >= the gap apart."""

import time
from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.modules.muse_login import pacing, service
from tests.integration.muse_login.conftest import Muse
from tests.support.muse_browser import MuseSite

GAP = 60


@pytest.fixture
def slept(muse_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """A gate of its own whose waits are recorded instead of slept, and a 60 s gap."""
    waits: list[float] = []
    monkeypatch.setattr(pacing, "gate", pacing.LoginGate(clock=time.monotonic, sleep=waits.append))
    muse_app.state.settings = muse_app.state.settings.model_copy(
        update={"login_min_gap_seconds": GAP}
    )
    return waits


def test_a_second_password_login_waits_for_the_rest_of_the_gap(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite, slept: list[float]
) -> None:
    first, second = make_muse("a@gmail.com"), make_muse("b@gmail.com")
    stages: list[str] = []

    service.ensure_cookies(muse_app, first.gmail_id)
    site.status = 401  # the fake site keeps one session for every browser: log the next one out
    service.ensure_cookies(muse_app, second.gmail_id, on_stage=stages.append)

    assert len(slept) == 1 and GAP - 10 < slept[0] <= GAP
    assert stages == [
        "Đang đăng nhập Muse bằng b@gmail.com",
        "Đang chờ lượt đăng nhập Muse cho b@gmail.com (mỗi lần cách nhau 60 giây)",
    ]


def test_a_browser_already_logged_in_takes_no_turn(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite, slept: list[float]
) -> None:
    first, second = make_muse("a@gmail.com"), make_muse("b@gmail.com")
    service.ensure_cookies(muse_app, first.gmail_id)
    site.status = 200  # muse.ai already knows the next browser

    service.ensure_cookies(muse_app, second.gmail_id)

    assert slept == []
    assert pacing.gate.would_wait(GAP) is True  # the first login's gap still runs


def test_login_waiting_tells_the_picker(muse_app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    gate = pacing.LoginGate()
    monkeypatch.setattr(pacing, "gate", gate)
    with gate.turn(1, gap=0):
        pass
    assert service.login_waiting(1) is False
