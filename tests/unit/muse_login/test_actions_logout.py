"""muse-login T6: the logout action on a scripted muse.ai (assumption 8)."""

import asyncio

import pytest

from app.modules.muse_login import actions
from app.modules.muse_login.errors import ActionFailed, NotLoggedIn
from tests.support.muse_browser import LOGOUT_CODES, MuseSite, xpaths

FAST = actions.Timing(step=0.05, check=0.05, login=0.1, poll=0.001)
PLAN = actions.ActionPlan(
    target=actions.Target(email="a@gmail.com", profile_name="P1"),
    xpaths=xpaths(LOGOUT_CODES),
    timing=FAST,
)


def logged_in_site() -> MuseSite:
    site = MuseSite(status=200).show(*LOGOUT_CODES)
    site.when_clicked("logout.logout", lambda: setattr(site, "status", 401))
    return site


def run(site: MuseSite) -> None:
    context = site.context()
    try:
        asyncio.run(actions.logout(PLAN, context))
    finally:
        # the action's own tab is closed whatever happened; the person's tab stays
        assert len(context.pages) == 1 and context.pages[0].visited == []


def test_logout_clicks_settings_then_log_out_in_a_tab_of_its_own() -> None:
    site = logged_in_site()

    run(site)

    assert site.clicks() == ["settings.settings", "settings.menu_settings", "logout.logout"]
    assert site.status == 401


def test_a_browser_not_logged_in_is_refused_without_a_click() -> None:
    site = logged_in_site()
    site.status = 401

    with pytest.raises(NotLoggedIn, match=r"^a@gmail\.com chưa đăng nhập Muse trên profile P1$"):
        run(site)
    assert site.clicks() == []


def test_a_missing_log_out_button_names_its_code() -> None:
    site = logged_in_site()
    site.hide("logout.logout")

    with pytest.raises(ActionFailed, match=r"^Không thấy logout\.logout sau 0\.05 giây$"):
        run(site)
    assert site.clicks() == ["settings.settings", "settings.menu_settings"]


def test_still_logged_in_after_the_click_fails() -> None:
    site = MuseSite(status=200).show(*LOGOUT_CODES)  # the click changes nothing

    with pytest.raises(ActionFailed, match=r"vẫn đăng nhập sau 0\.05 giây$"):
        run(site)


def test_the_check_waits_through_the_page_change_after_the_click() -> None:
    site = logged_in_site()
    site.when_clicked(
        "logout.logout", lambda: (setattr(site, "status", 401), setattr(site, "broken_fetches", 3))
    )

    run(site)

    assert site.status == 401


def test_the_settings_menu_item_missing_names_its_code() -> None:
    site = logged_in_site()
    site.hide("settings.menu_settings")

    with pytest.raises(ActionFailed, match=r"^Không thấy settings\.menu_settings sau 0\.05 giây$"):
        run(site)
    assert site.clicks() == ["settings.settings"]
