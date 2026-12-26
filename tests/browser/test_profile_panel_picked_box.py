"""The chosen-proxy box of the profile panel keeps its look (SPEC-chat-typing-picker B1).

Its class was `.picked`, which the add-media modal also gives a chosen tile; now `.picked-box`.
"""

from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser


def test_the_chosen_proxy_box_keeps_its_look(page_as: Callable[..., Page]) -> None:
    page = page_as("admin")
    page.goto("/profiles")
    page.click("#add-profile")
    box = page.locator("#panel [data-picked]")
    expect(box).to_have_text("Không dùng proxy")

    look = box.evaluate(
        """(el) => { const s = getComputedStyle(el);
          return [s.display, s.borderTopStyle, s.borderTopWidth, s.minHeight, s.paddingLeft]; }"""
    )

    assert look == ["flex", "solid", "1px", "36px", "10px"]
    assert box.evaluate("(el) => el.className") == "picked-box"
