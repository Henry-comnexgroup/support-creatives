"""D28 in the browser: delete from the header or the list, with the app's confirm dialog."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.chat.service import create_conversation, send_message
from app.modules.identity.models import User
from tests.browser.conftest import PASSWORD
from tests.conftest import create_user

pytestmark = pytest.mark.browser

CONFIRM = (
    "Xóa hội thoại “{}”? Mọi tin nhắn trong hội thoại sẽ mất hẳn, không khôi phục được. "
    "Ảnh, video vẫn còn trong Kho media."
)


def with_conversations(live_app: FastAPI, *titles: str) -> tuple[User, list[int]]:
    """A member with these conversations; each gets a message, the last one is the newest."""
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    ids = []
    with live_app.state.sessionmaker() as db:
        for title in titles:
            conversation = create_conversation(db, user.id, title)
            send_message(db, user.id, conversation.id, f"tin của {title}", [])
            ids.append(conversation.id)
    return user, ids


def test_delete_from_the_header_asks_first_then_opens_the_newest_left(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, (older, middle, newest) = with_conversations(live_app, "Đơn cũ", "Đơn giữa", "Đơn mới")
    page = page_as(user=user)
    page.goto(f"/chat/{middle}")
    dialog = page.locator("#confirm-dialog")

    page.get_by_role("button", name="Xóa hội thoại").click()
    expect(dialog).to_be_visible()
    expect(page.locator("#confirm-message")).to_have_text(CONFIRM.format("Đơn giữa"))
    dialog.get_by_role("button", name="Hủy").click()

    expect(dialog).to_be_hidden()
    expect(page.locator(".chat-item")).to_have_count(3)

    page.get_by_role("button", name="Xóa hội thoại").click()
    dialog.get_by_role("button", name="Xóa").click()

    expect(page).to_have_url(f"/chat/{newest}")
    expect(page.locator("#toasts .toast")).to_contain_text("Đã xóa hội thoại “Đơn giữa”")
    expect(page.locator(".chat-item")).to_have_count(2)
    expect(page.locator(f'.chat-item[data-conversation-id="{middle}"]')).to_have_count(0)
    assert older != newest


def test_deleting_the_last_conversation_shows_the_start(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, (only,) = with_conversations(live_app, "Đơn duy nhất")
    page = page_as(user=user)
    page.goto(f"/chat/{only}")

    page.get_by_role("button", name="Xóa hội thoại").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()

    expect(page.locator(".chat-start b")).to_have_text("Chưa có hội thoại nào")


def test_delete_from_the_list_keeps_the_open_conversation(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, (other, current) = with_conversations(live_app, "Đơn khác", "Đơn đang mở")
    page = page_as(user=user)
    page.goto(f"/chat/{current}")
    row = page.locator(f'.chat-item[data-conversation-id="{other}"]')
    button = row.get_by_role("button", name="Xóa Đơn khác")
    shown = row.locator(".chat-item-del")  # the button shows on hover only

    page.locator(".chat-title h1").hover()
    expect(shown).to_have_css("opacity", "0")
    row.hover()
    expect(shown).to_have_css("opacity", "1")
    button.click()
    expect(page.locator("#confirm-message")).to_have_text(CONFIRM.format("Đơn khác"))
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()

    expect(page).to_have_url(f"/chat/{current}")
    expect(row).to_have_count(0)
    expect(page.locator(".chat-title h1")).to_have_text("Đơn đang mở")


def test_another_tab_learns_the_conversation_is_gone_and_keeps_the_text(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, (shared,) = with_conversations(live_app, "Đơn hai tab")
    first, second = page_as(user=user), page_as(user=user)
    first.goto(f"/chat/{shared}")
    second.goto(f"/chat/{shared}")
    second.locator(".composer textarea").fill("chữ đang gõ")

    first.get_by_role("button", name="Xóa hội thoại").click()
    first.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()

    note = second.locator(".composer-note")
    expect(note).to_contain_text("Hội thoại này đã bị xóa.", timeout=12_000)
    expect(note.get_by_role("link", name="Về Chat")).to_have_attribute("href", "/chat")
    expect(second.locator(".composer textarea")).to_have_value("chữ đang gõ")
