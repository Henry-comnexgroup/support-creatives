"""muse-login T7: reset_agent on the fake launcher (success criteria 8 and 9)."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI

from app.modules.muse_login import service
from app.modules.muse_login.models import MuseAccountRow
from tests.integration.muse_login.conftest import Muse
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import Element, MuseSite


@pytest.fixture
def settings_page(site: MuseSite) -> MuseSite:
    site.status = 200
    site.show(
        "settings.settings",
        "settings.menu_settings",
        "settings.data_controls",
        "settings.input_agent_name",
        **{
            "settings.reset_muse": Element(text="Reset Muse"),
            "settings.button_reset": Element(disabled_checks=1),
        },
    )
    site.when_clicked("settings.button_reset", lambda: site.hide("settings.input_agent_name"))
    return site


def test_reset_returns_the_agent_and_leaves_the_cookies_alone(
    muse_app: FastAPI,
    make_muse: Callable[..., Muse],
    settings_page: MuseSite,
    launcher: FakeLauncher,
) -> None:
    muse = make_muse("a@gmail.com")
    service.ensure_cookies(muse_app, muse.gmail_id)
    with muse_app.state.sessionmaker() as db:
        before = db.get(MuseAccountRow, muse.gmail_id)
        assert before is not None
        cookies, cookies_at = before.cookies, before.cookies_at
    stages: list[str] = []

    name = service.reset_agent(muse_app, muse.gmail_id, on_stage=stages.append)

    assert name == "Muse"
    assert stages == ["Đang reset agent Muse của a@gmail.com"]
    assert ("fill", "settings.input_agent_name", "Muse") in settings_page.actions
    with muse_app.state.sessionmaker() as db:
        after = db.get(MuseAccountRow, muse.gmail_id)
        assert after is not None
        assert (after.state, after.cookies, after.cookies_at) == ("live", cookies, cookies_at)
    assert launcher.running == 0


def test_reset_of_a_browser_not_logged_in_refuses(
    muse_app: FastAPI, make_muse: Callable[..., Muse], settings_page: MuseSite
) -> None:
    settings_page.status = 401
    muse = make_muse()

    with pytest.raises(service.NotLoggedIn):
        service.reset_agent(muse_app, muse.gmail_id)
    assert settings_page.actions == []


def test_reset_on_a_gmail_not_usable_for_muse_never_opens(
    muse_app: FastAPI, make_muse: Callable[..., Muse], launcher: FakeLauncher
) -> None:
    muse = make_muse(proxy=False)

    with pytest.raises(service.NotEligible):
        service.reset_agent(muse_app, muse.gmail_id)
    with pytest.raises(service.NotEligible):
        service.logout(muse_app, muse.gmail_id)
    assert launcher.calls_count == 0
