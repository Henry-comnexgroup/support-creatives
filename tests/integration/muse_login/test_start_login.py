"""muse-login T5: start_login runs the login in the background for the chat's Gmail picker."""

from collections.abc import Callable

from fastapi import FastAPI

from app.modules.muse_login import service
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_login.conftest import Muse, wait_until
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import MuseSite


def state(app: FastAPI, gmail_id: int) -> str | None:
    with app.state.sessionmaker() as db:
        found = db.get(MuseAccountRow, gmail_id)
        return found.state if found is not None else None


def test_start_login_returns_at_once_and_says_it_is_running_until_done(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    launcher.delay = 0.3
    muse = make_muse()

    assert service.start_login(muse_app, muse.gmail_id) is True
    assert service.login_running(muse.gmail_id)
    assert service.start_login(muse_app, muse.gmail_id) is False  # one at a time per Gmail

    wait_until(lambda: not service.login_running(muse.gmail_id))
    assert state(muse_app, muse.gmail_id) == "live"
    assert launcher.calls_count == 1 and launcher.running == 0


def test_a_failed_background_login_lands_in_the_state_and_never_raises(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.login_page(error="Sai mật khẩu")
    muse = make_muse()

    assert service.start_login(muse_app, muse.gmail_id) is True
    wait_until(lambda: not service.login_running(muse.gmail_id))

    assert state(muse_app, muse.gmail_id) == "login_failed"


def test_a_gmail_not_usable_for_muse_ends_quietly(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse(proxy=False)

    assert service.start_login(muse_app, muse.gmail_id) is True
    wait_until(lambda: not service.login_running(muse.gmail_id))

    assert launcher.calls_count == 0 and state(muse_app, muse.gmail_id) is None
