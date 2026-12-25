"""muse-login T6: logout on the fake launcher (success criteria 7 and 9)."""

import threading
import time
from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.modules.browser_runtime import service as browser
from app.modules.muse_login import actions, service
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_login.conftest import Muse
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import LOGOUT_CODES, MuseSite


def row(app: FastAPI, gmail_id: int) -> MuseAccountRow | None:
    with app.state.sessionmaker() as db:
        return db.get(MuseAccountRow, gmail_id)


@pytest.fixture
def logged_in(site: MuseSite) -> MuseSite:
    site.status = 200
    site.show(*LOGOUT_CODES)
    site.when_clicked("logout.logout", lambda: setattr(site, "status", 401))
    return site


def test_logout_drops_the_cookies_and_closes_what_it_opened(
    muse_app: FastAPI, make_muse: Callable[..., Muse], logged_in: MuseSite, launcher: FakeLauncher
) -> None:
    muse = make_muse("a@gmail.com")
    service.ensure_cookies(muse_app, muse.gmail_id)
    stages: list[str] = []

    service.logout(muse_app, muse.gmail_id, on_stage=stages.append)

    assert logged_in.clicks() == ["settings.settings", "settings.menu_settings", "logout.logout"]
    assert stages == ["Đang đăng xuất Muse của a@gmail.com"]
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and (saved.state, saved.cookies, saved.cookies_at) == (
        "none",
        "",
        None,
    )
    assert launcher.running == 0 and launcher.calls_count == 2
    time.sleep(0.3)  # no automatic login slipped in after the module's own open
    assert row(muse_app, muse.gmail_id).state == "none"  # type: ignore[union-attr]


def test_logout_of_a_browser_not_logged_in_refuses_and_expires_live_cookies(
    muse_app: FastAPI, make_muse: Callable[..., Muse], logged_in: MuseSite
) -> None:
    muse = make_muse()
    service.ensure_cookies(muse_app, muse.gmail_id)
    logged_in.status = 401  # logged out by hand meanwhile

    with pytest.raises(service.NotLoggedIn, match="chưa đăng nhập Muse"):
        service.logout(muse_app, muse.gmail_id)

    assert logged_in.clicks() == []
    assert row(muse_app, muse.gmail_id).state == "expired"  # type: ignore[union-attr]


def test_a_missing_element_fails_names_the_code_and_closes_the_profile(
    muse_app: FastAPI, make_muse: Callable[..., Muse], logged_in: MuseSite, launcher: FakeLauncher
) -> None:
    logged_in.hide("logout.logout")
    muse = make_muse()

    with pytest.raises(service.ActionFailed) as caught:
        service.logout(muse_app, muse.gmail_id)

    assert str(caught.value) == "Không thấy logout.logout sau 10 giây"
    assert launcher.running == 0


def test_still_logged_in_after_the_click_keeps_the_cookies(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    logged_in: MuseSite,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "TIMING", actions.Timing(step=0.05, check=0.05, poll=0.001))
    muse = make_muse()
    service.ensure_cookies(muse_app, muse.gmail_id)
    logged_in.on_click.clear()

    with pytest.raises(service.ActionFailed, match="vẫn đăng nhập"):
        service.logout(muse_app, muse.gmail_id)
    assert row(muse_app, muse.gmail_id).state == "live"  # type: ignore[union-attr]


def test_logout_on_a_browser_the_user_opened_leaves_it_open(
    muse_app: FastAPI, make_muse: Callable[..., Muse], logged_in: MuseSite
) -> None:
    muse = make_muse()
    browser.open_profile(muse_app, muse.profile_id, actor=None)
    browser.runtime_of(muse_app).wait_running(muse.profile_id, timeout=5)

    service.logout(muse_app, muse.gmail_id)

    assert browser.runtime_of(muse_app).status(muse.profile_id).state == "running"


def test_logout_waits_for_a_login_of_the_same_gmail(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite, launcher: FakeLauncher
) -> None:
    launcher.delay = 0.3
    site.show(*LOGOUT_CODES)
    site.when_clicked("logout.logout", lambda: setattr(site, "status", 401))
    muse = make_muse()
    login = threading.Thread(target=service.ensure_cookies, args=(muse_app, muse.gmail_id))
    login.start()
    time.sleep(0.1)  # the login holds the Gmail's lock and is opening the browser

    service.logout(muse_app, muse.gmail_id)
    login.join(10)

    kinds = [code for _, code, _ in site.actions]
    assert kinds.index("login.password_confirm") < kinds.index("settings.settings")
    assert row(muse_app, muse.gmail_id).state == "none"  # type: ignore[union-attr]
