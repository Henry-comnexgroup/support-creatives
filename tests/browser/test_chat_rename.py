from collections.abc import Callable

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.chat.service import create_conversation
from tests.browser.conftest import PASSWORD
from tests.conftest import create_user

pytestmark = pytest.mark.browser


def test_rename_in_place_refuses_a_taken_title_and_keeps_what_was_typed(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        create_conversation(db, user.id, "Đơn áo beige")
        second = create_conversation(db, user.id)
        second_id = second.id
    page = page_as(user=user)
    page.goto(f"/chat/{second_id}")
    title = page.locator(".chat-title h1")
    field = page.locator(".chat-rename input")

    title.click()
    field.fill(" đơn ÁO BEIGE ")
    field.press("Enter")

    expect(page.locator(".chat-rename .err")).to_have_text("Bạn đã có hội thoại tên này")
    expect(field).to_have_value(" đơn ÁO BEIGE ")
    expect(field).to_be_focused()

    field.press("Escape")

    expect(title).to_be_visible()
    expect(title).to_have_text("Hội thoại 2")

    page.get_by_role("button", name="Đổi tên hội thoại").click()
    field.fill("Video lưng chữ V")
    field.press("Enter")

    expect(title).to_have_text("Video lưng chữ V")
    expect(page.locator(f'.chat-item[data-conversation-id="{second_id}"] b')).to_have_text(
        "Video lưng chữ V"
    )
    expect(page).to_have_title("Video lưng chữ V · Support Creatives")


def test_a_new_conversation_gets_the_next_system_title(page_as: Callable[..., Page]) -> None:
    page = page_as("member")
    page.goto("/chat")

    page.get_by_role("button", name="Bắt đầu hội thoại").click()
    expect(page.locator(".chat-title h1")).to_have_text("Hội thoại 1")
    page.get_by_role("button", name="Hội thoại mới").click()

    expect(page.locator(".chat-title h1")).to_have_text("Hội thoại 2")
    expect(page.locator(".chat-item")).to_have_count(2)
