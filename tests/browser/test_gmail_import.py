"""D35: the import panel takes proxies and Gmail accounts side by side, in a real browser."""

import itertools
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.identity.models import Permission, Role
from tests.support import proxies as servers

pytestmark = pytest.mark.browser
_roles = itertools.count(1)


def role_with(app: FastAPI, *permissions: str) -> str:
    key = f"d35_import_{next(_roles)}"
    with app.state.sessionmaker() as db:
        db.add(Role(key=key, name=key, permissions=[db.get(Permission, p) for p in permissions]))
        db.commit()
    return key


def open_import(page: Page) -> None:
    page.goto("/gmail")
    page.click("#import-gmail")
    expect(page.locator("#f-text")).to_be_visible()
    # the panel slides in: measure once it stands still, not halfway
    page.wait_for_function("() => document.getAnimations().every(a => a.playState !== 'running')")


def box(page: Page, selector: str) -> dict[str, float]:
    found = page.locator(selector).bounding_box()
    assert found is not None
    return found


@pytest.fixture
def slow_checks(live_app: FastAPI) -> Iterator[int]:
    """A proxy that never answers, with checks giving up after 2 s (the app is session-wide)."""
    before = live_app.state.settings
    live_app.state.settings = before.model_copy(update={"proxy_check_timeout": 2})
    with servers.black_hole() as port:
        yield port
    live_app.state.settings = before


def test_on_a_wide_screen_the_two_boxes_share_a_row(page_as: Callable[..., Page]) -> None:
    page = page_as("admin")
    open_import(page)

    proxies, gmail = box(page, "#f-proxy-text"), box(page, "#f-text")
    assert abs(proxies["y"] - gmail["y"]) < 2
    assert proxies["x"] + proxies["width"] <= gmail["x"]


def test_on_a_narrow_screen_the_proxy_box_sits_above(page_as: Callable[..., Page]) -> None:
    page = page_as("admin")
    page.set_viewport_size({"width": 600, "height": 900})
    open_import(page)

    proxies, gmail = box(page, "#f-proxy-text"), box(page, "#f-text")
    assert proxies["y"] + proxies["height"] <= gmail["y"]
    assert abs(proxies["x"] - gmail["x"]) < 2


def test_without_the_proxy_box_the_gmail_box_takes_the_whole_width(
    live_app: FastAPI, page_as: Callable[..., Page]
) -> None:
    key = role_with(live_app, "gmail.view", "gmail.manage", "profiles.view", "profiles.manage")
    page = page_as(key)
    open_import(page)

    expect(page.locator("#f-proxy-text")).to_have_count(0)
    gmail = box(page, "#f-text")
    panel = box(page, "#panel .panel-b")
    assert gmail["width"] > panel["width"] - 60


def test_the_button_waits_while_proxies_are_checked(
    page_as: Callable[..., Page], slow_checks: int
) -> None:
    page = page_as("admin")
    open_import(page)
    page.fill("#f-proxy-text", f"http://127.0.0.1:{slow_checks}")

    page.locator("#panel").get_by_role("button", name="Nhập", exact=True).click()

    expect(page.locator("#panel").get_by_role("button", name="Nhập", exact=True)).to_be_disabled()
    expect(page.locator(".import-busy")).to_be_visible()
    expect(page.locator("[data-import-proxies]")).to_be_visible(timeout=15_000)
    expect(page.locator("[data-proxies-dead]")).to_have_attribute("data-proxies-dead", "1")
