import time
from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser


def test_a_member_logs_in_and_sees_the_menu(page_as: Callable[..., Page]) -> None:
    started = time.monotonic()

    page = page_as("member")

    expect(page.locator("nav").get_by_role("link", name="Proxy")).to_be_visible()
    assert time.monotonic() - started < 15
