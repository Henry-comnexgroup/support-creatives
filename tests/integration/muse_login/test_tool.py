"""muse-login T8: the bench command `python -m app.tools.muse` (on the fake launcher)."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.tools import muse as tool
from tests.integration.muse_login.conftest import PASSWORD, Muse
from tests.support.muse_browser import LOGOUT_CODES, Element, MuseSite


def test_login_prints_the_steps_and_the_state_but_no_secret(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_muse("a@gmail.com")

    assert tool.main(["login", "--email", "A@gmail.com"], app=muse_app) == 0

    out = capsys.readouterr().out
    assert "Đang đăng nhập Muse bằng a@gmail.com" in out
    assert "A@gmail.com: Cookie sống (xuất lúc" in out and "2 cookie đã lưu" in out
    assert "value-of-" not in out and PASSWORD not in out


def test_logout_and_reset(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    site: MuseSite,
    capsys: pytest.CaptureFixture[str],
) -> None:
    site.status = 200
    site.show(
        *LOGOUT_CODES,
        "settings.data_controls",
        "settings.input_agent_name",
        **{"settings.reset_muse": Element(text="Reset Muse"), "settings.button_reset": Element()},
    )
    site.when_clicked("settings.button_reset", lambda: site.hide("settings.input_agent_name"))
    site.when_clicked("logout.logout", lambda: setattr(site, "status", 401))
    make_muse("a@gmail.com")

    assert tool.main(["reset", "--email", "a@gmail.com"], app=muse_app) == 0
    assert tool.main(["logout", "--email", "a@gmail.com"], app=muse_app) == 0

    out = capsys.readouterr().out
    assert 'Đã reset agent "Muse" của a@gmail.com' in out
    assert "Đã đăng xuất Muse của a@gmail.com" in out


def test_an_unknown_gmail_and_a_failure_exit_with_1(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    capsys: pytest.CaptureFixture[str],
) -> None:
    make_muse("khong-proxy@gmail.com", proxy=False)

    assert tool.main(["login", "--email", "ai@gmail.com"], app=muse_app) == 1
    assert tool.main(["logout", "--email", "khong-proxy@gmail.com"], app=muse_app) == 1

    err = capsys.readouterr().err
    assert "Không tìm thấy Gmail: ai@gmail.com" in err
    assert "Lỗi: Profile P" in err and "chưa có proxy" in err
