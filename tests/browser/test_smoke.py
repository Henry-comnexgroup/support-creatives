import time
from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser


def test_a_member_logs_in_and_sees_the_menu(page_as: Callable[..., Page]) -> None:
    started = time.monotonic()

    page = page_as("member")

    nav = page.locator("nav")
    expect(nav.get_by_role("link", name="Chat")).to_be_visible()
    expect(nav.get_by_role("link", name="Kho media")).to_be_visible()
    expect(nav.get_by_role("link", name="Proxy")).to_have_count(0)  # D27
    assert time.monotonic() - started < 15
