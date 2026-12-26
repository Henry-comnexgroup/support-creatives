"""muse-login T5: a person opens a profile, its Gmail is logged in (success criterion 6)."""

import logging
import time
from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.modules.browser_runtime import service as browser
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.muse_login import service
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_login.conftest import PASSWORD, Muse, wait_until
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import MuseSite, cookie


def row(app: FastAPI, gmail_id: int) -> MuseAccountRow | None:
    with app.state.sessionmaker() as db:
        return db.get(MuseAccountRow, gmail_id)


def state(app: FastAPI, gmail_id: int) -> str | None:
    found = row(app, gmail_id)
    return found.state if found is not None else None


def running(app: FastAPI, profile_id: int) -> bool:
    status = browser.runtime_of(app).status(profile_id)
    return status is not None and status.state == "running"


def test_a_person_opening_the_profile_logs_its_gmail_in_and_the_browser_stays_open(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite, launcher: FakeLauncher
) -> None:
    muse = make_muse("a@gmail.com")

    assert browser.open_profile(muse_app, muse.profile_id, "Quản Trị Viên") is True
    wait_until(lambda: state(muse_app, muse.gmail_id) == "live")

    assert site.fills() == [("input.input", "a@gmail.com"), ("input.password", PASSWORD)]
    assert running(muse_app, muse.profile_id)
    assert (launcher.calls_count, launcher.running, launcher.closed) == (1, 1, 0)


def test_already_logged_in_on_open_only_refreshes_the_cookies(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.status = 200
    muse = make_muse()

    browser.open_profile(muse_app, muse.profile_id, "an")
    wait_until(lambda: state(muse_app, muse.gmail_id) == "live")

    assert site.actions == []


def test_a_module_opening_the_profile_runs_no_login(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()

    browser.open_profile(muse_app, muse.profile_id, actor=None)
    wait_until(lambda: running(muse_app, muse.profile_id))
    time.sleep(0.3)  # time a hook would have had to start

    assert site.actions == [] and site.fetches == 0
    assert row(muse_app, muse.gmail_id) is None


def test_a_failed_login_never_fails_the_open(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.login_page(error="Tài khoản bị khóa")
    muse = make_muse()

    browser.open_profile(muse_app, muse.profile_id, "an")
    wait_until(lambda: state(muse_app, muse.gmail_id) == "login_failed")

    assert row(muse_app, muse.gmail_id).state_message == "Tài khoản bị khóa"  # type: ignore[union-attr]
    assert running(muse_app, muse.profile_id)


def test_a_profile_not_usable_for_muse_is_skipped_with_a_log_line(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO)
    muse = make_muse("khoa@gmail.com", status="disabled")

    browser.open_profile(muse_app, muse.profile_id, "an")
    wait_until(lambda: "skipped: not usable for Muse" in caplog.text)
    wait_until(lambda: running(muse_app, muse.profile_id))

    assert site.actions == [] and site.fetches == 0
    assert "khoa@gmail.com" not in caplog.text
    assert running(muse_app, muse.profile_id)


def test_a_profile_without_gmail_is_left_alone(
    muse_app: FastAPI, site: MuseSite, launcher: FakeLauncher
) -> None:
    from tests.integration.profiles.conftest import add_profile

    with muse_app.state.sessionmaker() as db:
        profile_id = add_profile(db, "Trống").id

    browser.open_profile(muse_app, profile_id, "an")
    wait_until(lambda: running(muse_app, profile_id))
    time.sleep(0.3)

    assert site.fetches == 0


def test_opening_a_profile_whose_browser_data_was_deleted_uses_the_saved_cookies(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()
    service._save_live(muse_app, muse.gmail_id, [cookie("stored_sess"), cookie("hatch_sess")])
    site.accepts = "stored_sess"  # the browser is logged out; the saved cookies log it in

    browser.open_profile(muse_app, muse.profile_id, "an")
    wait_until(lambda: len(site.added) == 1)
    wait_until(lambda: running(muse_app, muse.profile_id))
    time.sleep(0.2)

    assert site.fills() == [] and site.clicks() == []
    assert state(muse_app, muse.gmail_id) == "live"


# ----- D37: Meta holds the account -----


def gmail_status(app: FastAPI, gmail_id: int) -> str:
    with app.state.sessionmaker() as db:
        return db.get(GmailAccount, gmail_id).status  # type: ignore[union-attr]


def test_a_checkpoint_after_a_person_opens_the_profile_turns_the_gmail_to_verify(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.held_after_confirm("https://auth.meta.com/checkpoints/1/")
    muse = make_muse()

    browser.open_profile(muse_app, muse.profile_id, "an")
    wait_until(lambda: state(muse_app, muse.gmail_id) == "login_failed")

    assert gmail_status(muse_app, muse.gmail_id) == "verify"
    assert running(muse_app, muse.profile_id)  # the person goes on in that browser


def test_opening_the_profile_of_a_gmail_waiting_for_a_person_only_shows_muse(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    muse = make_muse("held@gmail.com", status="verify")

    with caplog.at_level(logging.INFO):
        browser.open_profile(muse_app, muse.profile_id, "an")
        wait_until(lambda: "muse.ai shown" in caplog.text)

    tab = site.contexts[0].pages[-1]
    assert tab.visited == ["https://muse.ai"]
    assert site.actions == [] and site.fetches == 0  # nothing filled, no login tried
    assert row(muse_app, muse.gmail_id) is None
    assert gmail_status(muse_app, muse.gmail_id) == "verify"
    assert "held@gmail.com" not in caplog.text
