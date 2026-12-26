"""muse-login T4: ensure_cookies on the fake launcher (success criteria 1-5)."""

import logging
import threading
from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy import delete

from app.modules.browser_runtime import service as browser
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity import clock
from app.modules.muse_login import service
from app.modules.muse_login.errors import CHECKPOINT_TEXT
from app.modules.muse_login.models import MuseAccountRow
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.xpaths.models import XPath
from app.modules.xpaths.service import XPathNotFound
from tests.integration.muse_login.conftest import PASSWORD, Muse, wait_until
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import MuseSite, cookie


def row(app: FastAPI, gmail_id: int) -> MuseAccountRow | None:
    with app.state.sessionmaker() as db:
        return db.get(MuseAccountRow, gmail_id)


def email_fills(site: MuseSite) -> int:
    return sum(1 for code, _ in site.fills() if code == "input.input")


def test_first_call_opens_logs_in_stores_encrypted_cookies_and_closes(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher, site: MuseSite
) -> None:
    muse = make_muse("a@gmail.com")
    stages: list[str] = []

    cookies = service.ensure_cookies(muse_app, muse.gmail_id, on_stage=stages.append)

    assert [c["name"] for c in cookies] == ["hatch_sess", "c_user"]
    assert stages == ["Đang đăng nhập Muse bằng a@gmail.com"]
    assert site.fills() == [("input.input", "a@gmail.com"), ("input.password", PASSWORD)]
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "live" and saved.cookies_at is not None
    assert "value-of-hatch_sess" not in saved.cookies  # encrypted
    with muse_app.state.sessionmaker() as db:
        assert service.read_cookies(db, muse_app.state.cipher, muse.gmail_id) == cookies
    assert (launcher.calls_count, launcher.running, launcher.closed) == (1, 0, 1)
    assert browser.runtime_of(muse_app).status(muse.profile_id) is None


def test_live_cookies_come_back_without_a_browser(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse()
    first = service.ensure_cookies(muse_app, muse.gmail_id)

    again = service.ensure_cookies(muse_app, muse.gmail_id, on_stage=pytest.fail)

    assert again == first
    assert launcher.calls_count == 1


def test_after_mark_expired_the_next_call_logs_in_again(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher, site: MuseSite
) -> None:
    muse = make_muse()
    service.ensure_cookies(muse_app, muse.gmail_id)
    before = row(muse_app, muse.gmail_id).cookies_at  # type: ignore[union-attr]
    with muse_app.state.sessionmaker() as db:
        service.mark_expired(db, muse.gmail_id, "Muse đã đăng xuất")
    assert row(muse_app, muse.gmail_id).state == "expired"  # type: ignore[union-attr]
    site.status = 401  # Muse ended the session

    service.ensure_cookies(muse_app, muse.gmail_id)

    after = row(muse_app, muse.gmail_id)
    assert after is not None and after.state == "live" and after.cookies_at >= before
    assert launcher.calls_count == 2 and email_fills(site) == 2


def test_a_browser_already_logged_in_is_only_exported(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.status = 200
    muse = make_muse()

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert site.actions == []
    assert row(muse_app, muse.gmail_id).state == "live"  # type: ignore[union-attr]


def test_wrong_password_fails_with_the_pages_text_and_records_it(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite, launcher: FakeLauncher
) -> None:
    site.login_page(error="Mật khẩu bạn nhập không đúng.")
    muse = make_muse()

    with pytest.raises(service.LoginFailed, match="Mật khẩu bạn nhập không đúng"):
        service.ensure_cookies(muse_app, muse.gmail_id)

    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "login_failed"
    assert saved.state_message == "Mật khẩu bạn nhập không đúng."
    assert launcher.running == 0  # opened here, closed again after the failure
    with muse_app.state.sessionmaker() as db:
        label = service.muse_account(db, muse_app.state.cipher, muse.gmail_id).state_label
    assert label == "Đăng nhập lỗi: Mật khẩu bạn nhập không đúng."


def test_no_session_cookie_fails_the_login(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.cookies = [cookie("c_user")]
    muse = make_muse()

    with pytest.raises(service.LoginFailed, match="hatch_sess"):
        service.ensure_cookies(muse_app, muse.gmail_id)
    assert row(muse_app, muse.gmail_id).state == "login_failed"  # type: ignore[union-attr]


def test_a_profile_with_two_gmail_is_not_eligible(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse()
    with muse_app.state.sessionmaker() as db:
        other = GmailAccount(email="b@gmail.com", password_encrypted="x")
        db.add(other)
        db.flush()
        db.add(ProfileGmailAccount(profile_id=muse.profile_id, gmail_account_id=other.id))
        db.commit()

    two_gmail = r"^Profile P\d+ có 2 Gmail; Muse cần mỗi profile 1 Gmail$"
    with pytest.raises(service.NotEligible, match=two_gmail):
        service.ensure_cookies(muse_app, muse.gmail_id)
    assert launcher.calls_count == 0


def test_a_profile_without_a_proxy_and_a_locked_gmail_are_not_eligible(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    no_proxy = make_muse(proxy=False)
    locked = make_muse(status="disabled")

    with pytest.raises(service.NotEligible, match="chưa có proxy: Muse chặn IP Việt Nam"):
        service.ensure_cookies(muse_app, no_proxy.gmail_id)
    with pytest.raises(service.NotEligible, match="Bị khóa"):
        service.ensure_cookies(muse_app, locked.gmail_id)
    with pytest.raises(service.NotEligible, match="Gmail không còn"):
        service.ensure_cookies(muse_app, 999_999)
    assert launcher.calls_count == 0
    assert row(muse_app, no_proxy.gmail_id) is None


def test_two_calls_at_once_log_in_once(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher, site: MuseSite
) -> None:
    launcher.delay = 0.2  # the first call is still opening when the second one starts
    muse = make_muse()
    results: list[list[dict]] = []

    def login() -> list[dict]:
        return service.ensure_cookies(muse_app, muse.gmail_id)

    threads = [
        threading.Thread(
            target=lambda: results.append(service.ensure_cookies(muse_app, muse.gmail_id))
        )
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(10)

    assert len(results) == 2 and results[0] == results[1]
    assert launcher.calls_count == 1 and email_fills(site) == 1


def test_a_browser_the_user_opened_stays_open(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse()
    browser.open_profile(muse_app, muse.profile_id, actor=None)
    browser.runtime_of(muse_app).wait_running(muse.profile_id, timeout=5)

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert browser.runtime_of(muse_app).status(muse.profile_id).state == "running"
    assert (launcher.calls_count, launcher.running) == (1, 1)


def test_a_missing_xpath_code_is_reported_before_the_browser_opens(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse()
    with muse_app.state.sessionmaker() as db:
        db.execute(delete(XPath).where(XPath.code == "login.use_password"))
        db.commit()

    with pytest.raises(XPathNotFound, match=r"login\.use_password"):
        service.ensure_cookies(muse_app, muse.gmail_id)
    assert launcher.calls_count == 0


def test_no_password_cookie_or_email_in_the_logs(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    ok = make_muse("ok@gmail.com")
    service.ensure_cookies(muse_app, ok.gmail_id)
    site.status = 401
    site.login_page(error="Sai")
    failing = make_muse("sai@gmail.com")
    with pytest.raises(service.LoginFailed):
        service.ensure_cookies(muse_app, failing.gmail_id)

    logs = caplog.text
    assert PASSWORD not in logs and "value-of-" not in logs
    assert "ok@gmail.com" not in logs and "sai@gmail.com" not in logs
    assert "Muse login of Gmail" in logs  # it does log, by id


def test_eligible_accounts_and_quota_blocks(
    muse_app: FastAPI, make_muse: Callable[..., Muse]
) -> None:
    b = make_muse("b@gmail.com")
    a = make_muse("a@gmail.com", status="new")
    make_muse("c@gmail.com", proxy=False)
    cipher = muse_app.state.cipher

    with muse_app.state.sessionmaker() as db:
        found = service.eligible_accounts(db, cipher)
        service.set_blocked(db, b.gmail_id, clock.now() + timedelta(hours=1), "week", "Hết lượt")
        with pytest.raises(ValueError, match="block kind"):
            service.set_blocked(db, b.gmail_id, clock.now(), "day", "x")
        blocked = service.muse_account(db, cipher, b.gmail_id)
        service.set_blocked(db, a.gmail_id, clock.now() - timedelta(minutes=1), "time", "Đã qua")
        over = service.muse_account(db, cipher, a.gmail_id)

    assert [(m.email, m.state_label) for m in found] == [
        ("a@gmail.com", "Chưa có cookie"),
        ("b@gmail.com", "Chưa có cookie"),
    ]
    assert found[0].proxy_url.startswith("http://127.0.0.1:")
    assert "proxy_url" not in repr(found[0])
    assert blocked.blocked and blocked.block_kind == "week" and blocked.block_message == "Hết lượt"
    assert not over.blocked


def test_accounts_by_use_gives_the_reason_for_each_held_gmail_that_cannot_be_used(
    muse_app: FastAPI, make_muse: Callable[..., Muse]
) -> None:
    make_muse("b@gmail.com")
    bare = make_muse("c@gmail.com", proxy=False)
    make_muse("a@gmail.com", status="disabled")
    with muse_app.state.sessionmaker() as db:
        db.add(GmailAccount(email="loose@gmail.com", password_encrypted="x", status="active"))
        db.commit()
        bare_name = db.get(Profile, bare.profile_id).name
        usable, unusable = service.accounts_by_use(db, muse_app.state.cipher)

    assert [m.email for m in usable] == ["b@gmail.com"]
    assert [(u.email, u.reason) for u in unusable] == [
        (
            "a@gmail.com",
            'Gmail a@gmail.com đang ở trạng thái "Bị khóa"; '
            'Muse chỉ dùng Gmail "Chưa dùng" hoặc "Đang dùng"',
        ),
        ("c@gmail.com", f"Profile {bare_name} chưa có proxy: Muse chặn IP Việt Nam"),
    ]  # a Gmail outside every profile ("loose") is left out


def test_the_wait_for_a_closing_browser_ends(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse()
    service.ensure_cookies(muse_app, muse.gmail_id)
    with muse_app.state.sessionmaker() as db:
        service.mark_expired(db, muse.gmail_id, "hết hạn")

    service.ensure_cookies(muse_app, muse.gmail_id)  # opens the same profile right after a close

    wait_until(lambda: launcher.running == 0)
    assert launcher.calls_count == 2


# ----- the Gmail's saved cookies first (SPEC-amend-login-cookie-first) -----


def save_cookies(app: FastAPI, gmail_id: int) -> None:
    """A Gmail with saved cookies, marked expired so the next call logs in again."""
    service._save_live(app, gmail_id, [cookie("stored_sess"), cookie("hatch_sess")])
    with app.state.sessionmaker() as db:
        service.mark_expired(db, gmail_id, "Muse đã đăng xuất")


def test_saved_cookies_that_still_work_log_in_without_the_password(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher, site: MuseSite
) -> None:
    muse = make_muse()
    save_cookies(muse_app, muse.gmail_id)
    site.accepts = "stored_sess"
    before = row(muse_app, muse.gmail_id).cookies_at  # type: ignore[union-attr]

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert site.fills() == [] and site.clicks() == []
    assert [[c["name"] for c in call] for call in site.added] == [["stored_sess", "hatch_sess"]]
    after = row(muse_app, muse.gmail_id)
    assert after is not None and after.state == "live" and after.cookies_at >= before
    assert launcher.running == 0


def test_expired_saved_cookies_fall_back_to_the_password_and_are_replaced(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()
    save_cookies(muse_app, muse.gmail_id)
    old = row(muse_app, muse.gmail_id).cookies  # type: ignore[union-attr]

    service.ensure_cookies(muse_app, muse.gmail_id)  # the site accepts nothing saved

    assert len(site.added) == 1 and email_fills(site) == 1
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "live" and saved.cookies != old


def test_both_ways_failing_keeps_the_old_cookies_and_records_the_password_failure(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.login_page(error="Mật khẩu bạn nhập không đúng.")
    muse = make_muse()
    save_cookies(muse_app, muse.gmail_id)
    old = row(muse_app, muse.gmail_id).cookies  # type: ignore[union-attr]

    with pytest.raises(service.LoginFailed, match="Mật khẩu bạn nhập không đúng"):
        service.ensure_cookies(muse_app, muse.gmail_id)

    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "login_failed" and saved.cookies == old


def test_unreadable_saved_cookies_fall_back_to_the_password(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    muse = make_muse()
    save_cookies(muse_app, muse.gmail_id)
    with muse_app.state.sessionmaker() as db:
        service._save(db, muse.gmail_id, cookies="not-a-valid-token")

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert site.added == [] and email_fills(site) == 1
    assert row(muse_app, muse.gmail_id).state == "live"  # type: ignore[union-attr]


def test_saved_cookies_never_reach_the_log(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    muse = make_muse()
    save_cookies(muse_app, muse.gmail_id)
    site.accepts = "stored_sess"

    service.ensure_cookies(muse_app, muse.gmail_id)

    assert "value-of-" not in caplog.text and PASSWORD not in caplog.text


# ----- D37: Meta holds the account -----

CHECKPOINT_URL = "https://auth.meta.com/checkpoints/675270400317265/"


def gmail_status(app: FastAPI, gmail_id: int) -> str:
    with app.state.sessionmaker() as db:
        return db.get(GmailAccount, gmail_id).status  # type: ignore[union-attr]


def test_a_login_meta_holds_turns_the_gmail_to_verify(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    caplog: pytest.LogCaptureFixture,
) -> None:
    site.held_after_confirm(CHECKPOINT_URL)
    muse = make_muse("a@gmail.com")

    with caplog.at_level(logging.INFO), pytest.raises(service.Checkpoint) as caught:
        service.ensure_cookies(muse_app, muse.gmail_id)

    assert str(caught.value) == CHECKPOINT_TEXT
    assert gmail_status(muse_app, muse.gmail_id) == "verify"
    saved = row(muse_app, muse.gmail_id)
    assert saved is not None and saved.state == "login_failed"
    assert saved.state_message == CHECKPOINT_TEXT
    assert saved.cookies == ""  # the held session's cookies are never kept
    assert "a@gmail.com" not in caplog.text and PASSWORD not in caplog.text


def test_a_held_gmail_leaves_the_usable_list_with_its_reason(
    muse_app: FastAPI, make_muse: Callable[..., Muse], site: MuseSite
) -> None:
    site.held_after_confirm(CHECKPOINT_URL)
    muse = make_muse("a@gmail.com")
    with pytest.raises(service.Checkpoint):
        service.ensure_cookies(muse_app, muse.gmail_id)

    with muse_app.state.sessionmaker() as db:
        usable, unusable = service.accounts_by_use(db, muse_app.state.cipher)

    assert usable == []
    assert [u.gmail_id for u in unusable] == [muse.gmail_id]
    assert '"Cần xác minh"' in unusable[0].reason


def test_mark_checkpoint_keeps_a_status_a_person_chose(
    muse_app: FastAPI, make_muse: Callable[..., Muse]
) -> None:
    muse = make_muse(status="disabled")

    with muse_app.state.sessionmaker() as db:
        service.mark_checkpoint(db, muse.gmail_id, CHECKPOINT_TEXT)

    assert gmail_status(muse_app, muse.gmail_id) == "disabled"
    assert row(muse_app, muse.gmail_id).state == "login_failed"  # type: ignore[union-attr]
