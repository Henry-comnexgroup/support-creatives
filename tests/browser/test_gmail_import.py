"""D35: the Gmail import panel in a real browser.

Sửa đổi 1 (2026-12-26): the panel has only the Gmail box again, at the normal panel width.
"""

import time
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from tests.integration.profiles.conftest import FakeGenerator

pytestmark = pytest.mark.browser
PANEL_WIDTH = 480  # .panel { width: min(480px, 100vw) }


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


class SlowGenerator(FakeGenerator):
    """Camoucat takes its time: about a second per profile."""

    def __call__(self, os: str) -> dict[str, Any]:
        time.sleep(1)
        return super().__call__(os)


@pytest.fixture
def slow_fingerprints(live_app: FastAPI) -> Iterator[None]:
    """The live app is shared by the session: put Camoucat back afterwards."""
    before = getattr(live_app.state, "fingerprint_generator", None)
    live_app.state.fingerprint_generator = SlowGenerator()
    yield
    live_app.state.fingerprint_generator = before


def test_the_panel_has_one_box_at_the_normal_width(page_as: Callable[..., Page]) -> None:
    page = page_as("admin")
    open_import(page)

    expect(page.locator("#panel textarea")).to_have_count(1)
    expect(page.locator("#panel")).not_to_contain_text("Danh sách proxy")
    assert box(page, "#panel")["width"] <= PANEL_WIDTH
    gmail, body = box(page, "#f-text"), box(page, "#panel .panel-b")
    assert gmail["width"] > body["width"] - 60  # the Gmail box takes the whole width


def test_the_button_waits_while_the_profiles_are_made(
    page_as: Callable[..., Page], slow_fingerprints: None
) -> None:
    page = page_as("admin")
    open_import(page)
    page.fill("#f-text", "cho.lau.1@example.org  p#1\ncho.lau.2@example.org  p#2")

    page.locator("#panel").get_by_role("button", name="Nhập", exact=True).click()

    expect(page.locator("#panel").get_by_role("button", name="Nhập", exact=True)).to_be_disabled()
    expect(page.locator(".import-busy")).to_have_text("Đang nhập…")
    expect(page.locator(".import-busy")).to_be_visible()
    expect(page.locator("[data-import-assigned]")).to_be_visible(timeout=15_000)
