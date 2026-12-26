"""muse-login T7: the reset action on a scripted muse.ai (assumption 9)."""

import asyncio

import pytest

from app.modules.muse_login import actions
from app.modules.muse_login.errors import ActionFailed, NotLoggedIn
from tests.support.muse_browser import RESET_CODES, Element, MuseSite, xpaths

FAST = actions.Timing(step=0.05, check=0.05, login=0.1, poll=0.001)
PLAN = actions.ActionPlan(
    target=actions.Target(email="a@gmail.com", profile_name="P1"),
    xpaths=xpaths(RESET_CODES),
    timing=FAST,
)


def muse_settings(text: str = "Reset Muse", disabled_checks: int = 0) -> MuseSite:
    site = MuseSite(status=200).show(
        "settings.settings",
        "settings.menu_settings",
        "settings.data_controls",
        "settings.input_agent_name",
        **{
            "settings.reset_muse": Element(text=text),
            "settings.button_reset": Element(disabled_checks=disabled_checks),
        },
    )
    site.when_clicked("settings.button_reset", lambda: site.hide("settings.input_agent_name"))
    return site


def run(site: MuseSite) -> str:
    context = site.context()
    try:
        return asyncio.run(actions.reset(PLAN, context))
    finally:
        assert len(context.pages) == 1  # its own tab is closed whatever happened


def test_reset_follows_the_users_steps_and_returns_the_agents_name() -> None:
    site = muse_settings()

    assert run(site) == "Muse"
    assert site.actions == [
        ("click", "settings.settings", "first"),
        ("click", "settings.menu_settings", "first"),
        ("click", "settings.data_controls", "first"),
        ("click", "settings.reset_muse", "first"),
        ("fill", "settings.input_agent_name", "Muse"),
        ("click", "settings.button_reset", "last"),
    ]


def test_a_browser_not_logged_in_is_refused_without_a_click() -> None:
    site = muse_settings()
    site.status = 401

    with pytest.raises(NotLoggedIn):
        run(site)
    assert site.actions == []


def test_text_without_reset_in_front_stops_before_clicking_it() -> None:
    site = muse_settings(text="Delete Muse")

    with pytest.raises(ActionFailed, match='Không đọc được tên agent từ "Delete Muse"'):
        run(site)
    assert "settings.reset_muse" not in site.clicks()


def test_a_reset_button_still_disabled_after_the_wait_is_not_clicked() -> None:
    site = muse_settings(disabled_checks=-1)

    with pytest.raises(ActionFailed) as caught:
        run(site)

    assert str(caught.value) == (
        'Nút Reset vẫn bị khóa sau 0.05 giây; tên agent "Muse" có thể không khớp'
    )
    assert "settings.button_reset" not in site.clicks()


def test_a_reset_button_enabled_after_two_checks_is_clicked() -> None:
    site = muse_settings(disabled_checks=2)

    assert run(site) == "Muse"
    assert site.clicks()[-1] == "settings.button_reset"


def test_a_dialog_that_does_not_close_fails() -> None:
    site = muse_settings()
    site.on_click.clear()

    with pytest.raises(ActionFailed, match="hộp xác nhận chưa đóng"):
        run(site)


def test_a_missing_data_controls_names_its_code() -> None:
    site = muse_settings()
    site.hide("settings.data_controls")

    with pytest.raises(ActionFailed, match=r"^Không thấy settings\.data_controls sau 0\.05 giây$"):
        run(site)
