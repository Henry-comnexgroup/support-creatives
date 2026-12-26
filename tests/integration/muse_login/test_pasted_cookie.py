"""D38: the cookie pasted with a Gmail gets one try at its Muse login, on every login path."""

import logging
from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.modules.browser_runtime import service as browser
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.muse_login import actions, service
from app.modules.muse_login.errors import LoginFailed
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_login.conftest import Muse, wait_until
from tests.support.muse_browser import Element, MuseSite, cookie

PASTED = "c_user=100099; xs=bi-mat-xs"


def paste(app: FastAPI, gmail_id: int, text: str = PASTED, state: str = "untried") -> None:
    with app.state.sessionmaker() as db:
        account = db.get(GmailAccount, gmail_id)
        assert account is not None
        account.cookies_encrypted = app.state.cipher.encrypt(text)
        account.cookie_state = state
        db.commit()


def gmail(app: FastAPI, gmail_id: int) -> GmailAccount:
    with app.state.sessionmaker() as db:
        account = db.get(GmailAccount, gmail_id)
        assert account is not None
        db.expunge(account)
        return account


def muse_state(app: FastAPI, gmail_id: int) -> str | None:
    with app.state.sessionmaker() as db:
        row = db.get(MuseAccountRow, gmail_id)
        return row.state if row is not None else None


def pasted_loads(site: MuseSite) -> list[list[str]]:
    return [[c["name"] for c in call] for call in site.added]


def test_a_working_pasted_cookie_logs_in_without_the_password_and_is_marked_used(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse("a@gmail.com")
    paste(muse_app, muse.gmail_id)
    site.accepts = "xs"
    stages: list[str] = []

    service.ensure_cookies(muse_app, muse.gmail_id, on_stage=stages.append)

    assert stages == ["Đang đăng nhập Muse bằng a@gmail.com (thử cookie đi kèm)"]
    assert site.fills() == [] and pasted_loads(site) == [["c_user", "xs"]]
    assert muse_state(muse_app, muse.gmail_id) == "live"
    account = gmail(muse_app, muse.gmail_id)
    assert account.cookie_state == "used" and account.cookie_tried_at is not None


def test_a_dead_pasted_cookie_falls_back_to_the_password_and_is_marked_dead(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()
    paste(muse_app, muse.gmail_id)

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert pasted_loads(site) == [["c_user", "xs"]]
    assert ("xs", ".facebook.com", "/") in site.cleared
    assert [code for code, _ in site.fills()] == ["input.input", "input.password"]
    assert muse_state(muse_app, muse.gmail_id) == "live"
    assert gmail(muse_app, muse.gmail_id).cookie_state == "dead"


def test_a_dead_pasted_cookie_is_recorded_even_when_the_password_fails_too(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()
    paste(muse_app, muse.gmail_id)
    site.login_page(error="Mật khẩu không đúng")

    with pytest.raises(LoginFailed, match="Mật khẩu không đúng"):
        service.ensure_cookies(muse_app, muse.gmail_id)

    assert muse_state(muse_app, muse.gmail_id) == "login_failed"
    assert gmail(muse_app, muse.gmail_id).cookie_state == "dead"


@pytest.mark.parametrize("tried", ["used", "dead"])
def test_a_tried_pasted_cookie_is_never_loaded_again(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite, tried: str
) -> None:
    muse = make_muse("a@gmail.com")
    paste(muse_app, muse.gmail_id, state=tried)
    stages: list[str] = []

    service.ensure_cookies(muse_app, muse.gmail_id, on_stage=stages.append)

    assert site.added == [] and stages == ["Đang đăng nhập Muse bằng a@gmail.com"]
    assert gmail(muse_app, muse.gmail_id).cookie_state == tried


def test_a_browser_already_logged_in_leaves_the_pasted_cookie_untried(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.status = 200
    muse = make_muse()
    paste(muse_app, muse.gmail_id)

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert site.added == [] and gmail(muse_app, muse.gmail_id).cookie_state == "untried"


def test_a_person_opening_the_profile_uses_the_pasted_cookie(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()
    paste(muse_app, muse.gmail_id)
    site.accepts = "xs"

    assert browser.open_profile(muse_app, muse.profile_id, "Quản Trị Viên") is True
    wait_until(lambda: muse_state(muse_app, muse.gmail_id) == "live")

    assert site.fills() == []
    wait_until(lambda: gmail(muse_app, muse.gmail_id).cookie_state == "used")


def test_the_login_step_of_a_recovery_uses_an_untried_pasted_cookie(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(service, "TIMING", actions.Timing(step=0.05, check=0.05, poll=0.001))
    site.status = 200
    site.show(
        "settings.settings",
        "settings.menu_settings",
        "settings.data_controls",
        "settings.input_agent_name",
        "logout.logout",
        **{"settings.reset_muse": Element(text="Reset Muse"), "settings.button_reset": Element()},
    )
    site.when_clicked("settings.button_reset", lambda: site.hide("settings.input_agent_name"))
    site.when_clicked("logout.logout", lambda: setattr(site, "status", 401))
    site.accepts = "xs"
    muse = make_muse()
    # the clear step empties the browser: here the pasted cookie brings Muse's session cookie
    paste(muse_app, muse.gmail_id, "hatch_sess=s1; xs=bi-mat-xs")

    service.recover(muse_app, muse.gmail_id, "muse_session_broken")

    assert pasted_loads(site) == [["hatch_sess", "xs"]]
    assert "login.password_confirm" not in site.clicks()
    assert muse_state(muse_app, muse.gmail_id) == "live"
    assert gmail(muse_app, muse.gmail_id).cookie_state == "used"


def test_the_pasted_cookie_never_reaches_the_log(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    muse = make_muse("bi-mat@gmail.com")
    paste(muse_app, muse.gmail_id)
    site.accepts = "xs"
    site.cookies.append(cookie("hatch_extra"))

    with caplog.at_level(logging.DEBUG):
        service.ensure_cookies(muse_app, muse.gmail_id)

    text = caplog.text
    assert "imported cookie used" in text
    assert not any(secret in text for secret in ("bi-mat-xs", "100099", "bi-mat@gmail.com"))
