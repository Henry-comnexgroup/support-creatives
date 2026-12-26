"""muse-login T8: the bench command `python -m app.tools.muse` (on the fake launcher)."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.tools import muse as tool
from tests.integration.muse_login.conftest import PASSWORD, Muse
from tests.support.muse_browser import LOGOUT_CODES, Element, MuseSite, cookie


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


def test_recover_prints_each_step_and_an_unknown_kind_exits_with_1(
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
    login = site.on_click["//login.password_confirm"]
    site.when_clicked(
        "login.password_confirm", lambda: (login(), site.cookies.append(cookie("hatch_sess")))
    )
    make_muse("a@gmail.com")

    assert (
        tool.main(
            ["recover", "--kind", "muse_session_broken", "--email", "a@gmail.com"], app=muse_app
        )
        == 0
    )
    assert tool.main(["recover", "--kind", "khong-co", "--email", "a@gmail.com"], app=muse_app) == 1

    captured = capsys.readouterr()
    assert "Đang reset agent Muse của a@gmail.com" in captured.out
    assert "Đang đăng nhập lại Muse của a@gmail.com" in captured.out
    assert "Đã chữa lỗi muse_session_broken của a@gmail.com" in captured.out
    assert "value-of-" not in captured.out and PASSWORD not in captured.out
    assert "Lỗi: Loại lỗi Muse không có: khong-co" in captured.err


# ----- antidetect-audit T1: `muse audit` -----


def _store(app: FastAPI, gmail_id: int, names: list[str], state: str = "live") -> None:
    from app.modules.muse_login import cookies as cookie_rules
    from app.modules.muse_login.models import MuseAccountRow

    exported = [{"name": n, "value": f"value-of-{n}", "domain": "muse.ai"} for n in names]
    with app.state.sessionmaker() as db:
        db.add(
            MuseAccountRow(
                gmail_account_id=gmail_id,
                cookies=cookie_rules.encrypt(app.state.cipher, exported),
                state=state,
            )
        )
        db.commit()


def test_audit_lists_each_gmail_with_its_cookie_marks_but_no_value(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    launcher: object,
    capsys: pytest.CaptureFixture[str],
) -> None:
    good = make_muse("tot@gmail.com")
    held = make_muse("bi-giu@gmail.com")
    make_muse("chua-dung@gmail.com")  # no Muse row: not listed
    _store(muse_app, good.gmail_id, ["hatch_sess", "hatch_vml"])
    _store(muse_app, held.gmail_id, ["hatch_sess", "__Host-hatch_checkpoint_resume"])

    assert tool.main(["audit"], app=muse_app) == 0

    lines = capsys.readouterr().out.splitlines()
    good_line = next(line for line in lines if "tot@gmail.com" in line)
    held_line = next(line for line in lines if "bi-giu@gmail.com" in line)
    assert "checkpoint: không" in good_line and "hatch_vml: có" in good_line
    assert "checkpoint: CÓ" in held_line and "hatch_vml: không" in held_line
    assert f"#{held.gmail_id}" in held_line and "Cookie sống" in held_line
    assert not any("chua-dung@gmail.com" in line for line in lines)
    assert "Có dấu checkpoint: 1/2" in lines[-1]
    assert not any("value-of-" in line for line in lines)
    assert launcher.calls_count == 0  # type: ignore[attr-defined]


def test_login_still_needs_an_email(muse_app: FastAPI, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        tool.main(["login"], app=muse_app)

    assert stopped.value.code == 2
    assert "--email" in capsys.readouterr().err
