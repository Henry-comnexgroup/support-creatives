from collections.abc import Callable

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.browser


def open_new_conversation(page_as: Callable[..., Page]) -> Page:
    page = page_as("member")
    page.goto("/chat")
    page.get_by_role("button", name="Bắt đầu hội thoại").click()
    expect(page.locator(".chat-title h1")).to_have_text("Hội thoại 1")
    return page


def test_enter_sends_and_the_bubble_appears_on_the_right(page_as: Callable[..., Page]) -> None:
    page = open_new_conversation(page_as)
    field = page.get_by_role("textbox", name="Nhắn tin")
    send = page.get_by_role("button", name="Gửi")

    expect(page.locator(".chat-none")).to_be_visible()
    expect(send).to_be_disabled()
    field.fill("hello muse")
    expect(send).to_be_enabled()
    field.press("Enter")

    bubble = page.locator(".msg.out .bubble")
    expect(bubble).to_have_text("hello muse")
    expect(field).to_have_value("")
    expect(field).to_be_focused()
    expect(send).to_be_disabled()
    expect(page.locator(".chat-none")).to_have_count(0)
    expect(page.locator(".chat-sep")).to_have_count(1)
    expect(page.locator(".chat-item.on .chat-item-prev")).to_have_text("hello muse")

    page.reload()
    expect(page.locator(".msg.out .bubble")).to_have_text("hello muse")


def test_shift_enter_makes_a_new_line_and_the_box_grows(page_as: Callable[..., Page]) -> None:
    page = open_new_conversation(page_as)
    field = page.get_by_role("textbox", name="Nhắn tin")
    height = field.bounding_box()["height"]  # type: ignore[index]

    field.type("dòng một")
    field.press("Shift+Enter")
    field.type("dòng hai")

    expect(field).to_have_value("dòng một\ndòng hai")
    assert field.bounding_box()["height"] > height  # type: ignore[index]
    page.get_by_role("button", name="Gửi").click()
    expect(page.locator(".msg.out .bubble")).to_have_text("dòng một\ndòng hai")


def test_the_box_stops_growing_after_eight_lines(page_as: Callable[..., Page]) -> None:
    page = open_new_conversation(page_as)
    field = page.get_by_role("textbox", name="Nhắn tin")

    field.fill("\n".join(f"dòng {n}" for n in range(8)))
    eight = field.bounding_box()["height"]  # type: ignore[index]
    field.fill("\n".join(f"dòng {n}" for n in range(20)))

    assert field.bounding_box()["height"] == eight  # type: ignore[index]
    assert field.evaluate("el => getComputedStyle(el).overflowY") == "auto"
