"""muse-recovery T4: service.recover on the fake launcher (SPEC-muse-recovery success criteria)."""

import threading
from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.modules.muse_login import actions, recovery, service
from app.modules.muse_login.errors import RecoveryFailed, UnknownErrorKind
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_login.conftest import Muse, wait_until
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import Element, MuseSite, cookie

KIND = "muse_session_broken"


def row(app: FastAPI, gmail_id: int) -> MuseAccountRow | None:
    with app.state.sessionmaker() as db:
        return db.get(MuseAccountRow, gmail_id)


@pytest.fixture(autouse=True)
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "TIMING", actions.Timing(step=0.05, check=0.05, poll=0.001))


@pytest.fixture
def broken(site: MuseSite) -> MuseSite:
    """Logged in, with settings, reset and logout on the page; the login form answers a login."""
    site.status = 200
    site.show(
        "settings.settings",
        "settings.menu_settings",
        "settings.data_controls",
        "settings.input_agent_name",
        "logout.logout",
        **{
            "settings.reset_muse": Element(text="Reset Muse"),
            "settings.button_reset": Element(),
        },
    )
    site.when_clicked("settings.button_reset", lambda: site.hide("settings.input_agent_name"))
    site.when_clicked("logout.logout", lambda: setattr(site, "status", 401))
    login = site.on_click["//login.password_confirm"]

    def confirm() -> None:
        login()
        site.cookies.extend([cookie("hatch_sess"), cookie("fresh")])

    site.when_clicked("login.password_confirm", confirm)
    return site


def test_the_four_steps_run_in_order_on_one_open_and_end_logged_in(
    muse_app: FastAPI, make_muse: Callable[..., Muse], broken: MuseSite, launcher: FakeLauncher
) -> None:
    muse = make_muse("a@gmail.com")
    stages: list[str] = []

    service.recover(muse_app, muse.gmail_id, KIND, on_stage=stages.append)

    assert stages == [
        "Đang reset agent Muse của a@gmail.com",
        "Đang đăng xuất Muse của a@gmail.com",
        "Đang xóa cookie trình duyệt Muse của a@gmail.com",
        "Đang đăng nhập lại Muse của a@gmail.com",
    ]
    clicks = broken.clicks()
    assert clicks.index("settings.button_reset") < clicks.index("logout.logout")
    assert clicks.index("logout.logout") < clicks.index("login.password_confirm")
    assert [item["name"] for item in broken.cookies] == ["hatch_sess", "fresh"]  # the old ones gone
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "live" and saved.cookies
    assert launcher.calls_count == 1 and launcher.running == 0


def test_a_browser_not_logged_in_stops_at_the_first_step(
    muse_app: FastAPI, make_muse: Callable[..., Muse], broken: MuseSite
) -> None:
    broken.status = 401
    muse = make_muse("a@gmail.com")

    with pytest.raises(RecoveryFailed) as caught:
        service.recover(muse_app, muse.gmail_id, KIND)

    assert caught.value.step == "reset_agent"
    assert "settings.button_reset" not in broken.clicks()
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "login_failed"
    assert saved.state_message.startswith("reset agent: ")
    assert broken.cookies  # the browser's cookies were not touched


def test_a_step_that_fails_stops_the_ones_after_it(
    muse_app: FastAPI, make_muse: Callable[..., Muse], broken: MuseSite
) -> None:
    del broken.elements["//logout.logout"]
    muse = make_muse("a@gmail.com")

    with pytest.raises(RecoveryFailed, match=r"đăng xuất: .*logout\.logout") as caught:
        service.recover(muse_app, muse.gmail_id, KIND)

    assert caught.value.step == "logout"
    assert "settings.button_reset" in broken.clicks()
    assert broken.cookies  # clear_browser_cookies did not run
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "login_failed"
    assert saved.state_message.startswith("đăng xuất: ")


def test_an_unknown_kind_opens_no_browser(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse("a@gmail.com")

    with pytest.raises(UnknownErrorKind):
        service.recover(muse_app, muse.gmail_id, "khong-co")

    assert launcher.calls_count == 0


def test_a_new_kind_is_one_line_in_the_table(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    broken: MuseSite,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(recovery.RECOVERIES, "muse_other", ("logout", "login"))
    muse = make_muse("a@gmail.com")

    service.recover(muse_app, muse.gmail_id, "muse_other")

    assert "settings.button_reset" not in broken.clicks()
    assert "login.password_confirm" in broken.clicks()


def test_every_step_in_the_table_has_a_runner() -> None:
    assert set(recovery.STEPS) == set(service.STEP_RUNNERS)


def test_two_recoveries_of_one_gmail_do_not_overlap(
    muse_app: FastAPI, make_muse: Callable[..., Muse], broken: MuseSite
) -> None:
    muse = make_muse("a@gmail.com")
    done = threading.Event()

    def run() -> None:
        service.recover(muse_app, muse.gmail_id, KIND)
        done.set()

    with service._gmail_lock(muse.gmail_id):
        thread = threading.Thread(target=run)
        thread.start()
        assert not done.wait(0.3)  # waits for the lock
        assert broken.clicks() == []
    wait_until(done.is_set)
    thread.join()


def test_the_login_step_after_clearing_cookies_does_not_load_the_forgotten_ones(
    muse_app: FastAPI, make_muse: Callable[..., Muse], broken: MuseSite
) -> None:
    muse = make_muse("a@gmail.com")
    service._save_live(muse_app, muse.gmail_id, [cookie("broken_sess"), cookie("hatch_sess")])
    broken.accepts = "broken_sess"  # these would log in again, and bring the broken session back

    service.recover(muse_app, muse.gmail_id, KIND)

    assert broken.added == []  # forgotten by the clear step, so the password steps ran
    assert "login.password_confirm" in broken.clicks()


def test_a_checkpoint_at_the_login_step_turns_the_gmail_to_verify(
    muse_app: FastAPI, make_muse: Callable[..., Muse], broken: MuseSite
) -> None:
    """D37 on the bench: the recovery's login meets Meta's check like any other login."""
    from app.modules.gmail_accounts.models import GmailAccount

    def held() -> None:
        broken.status, broken.session_body = 200, "unavailable"
        broken.location = "https://auth.meta.com/checkpoints/1/"

    broken.when_clicked("login.password_confirm", held)
    muse = make_muse("a@gmail.com")

    with pytest.raises(RecoveryFailed) as caught:
        service.recover(muse_app, muse.gmail_id, KIND)

    assert caught.value.step == "login"
    with muse_app.state.sessionmaker() as db:
        assert db.get(GmailAccount, muse.gmail_id).status == "verify"  # type: ignore[union-attr]
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "login_failed"
