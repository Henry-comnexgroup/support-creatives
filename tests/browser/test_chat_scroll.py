from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.chat.models import Message
from app.modules.chat.service import create_conversation
from tests.browser.conftest import PASSWORD
from tests.conftest import create_user

pytestmark = pytest.mark.browser
START = datetime(2026, 12, 24, 1, 0, tzinfo=UTC)


def conversation_with(live_app: FastAPI, count: int) -> tuple[object, int]:
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        conversation = create_conversation(db, user.id)
        for n in range(count):
            db.add(
                Message(
                    conversation_id=conversation.id,
                    direction="out",
                    status="saved",
                    body=f"tin số {n}",
                    created_at=START + timedelta(minutes=n),
                )
            )
        db.commit()
        return user, conversation.id


def incoming(live_app: FastAPI, conversation_id: int, body: str) -> None:
    with live_app.state.sessionmaker() as db:
        db.add(Message(conversation_id=conversation_id, direction="in", body=body))
        db.commit()


def test_scrolling_up_loads_older_messages_without_moving_the_one_being_read(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, conversation_id = conversation_with(live_app, 120)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    messages = page.locator("#chat-messages .msg")
    expect(messages).to_have_count(50)
    expect(page.get_by_text("tin số 119", exact=True)).to_be_in_viewport()

    reading = page.get_by_text("tin số 70", exact=True)
    page.locator("#chat-scroll").evaluate("el => { el.scrollTop = 0; }")

    expect(messages).to_have_count(100)
    top = reading.bounding_box()
    page.wait_for_timeout(300)
    assert top is not None and abs(reading.bounding_box()["y"] - top["y"]) < 2  # type: ignore[index]
    expect(page.get_by_text("tin số 70", exact=True)).to_be_in_viewport()
    page.locator("#chat-scroll").evaluate("el => { el.scrollTop = 0; }")
    expect(messages).to_have_count(120)
    page.locator("#chat-scroll").evaluate("el => { el.scrollTop = 0; }")
    page.wait_for_timeout(500)
    expect(messages).to_have_count(120)
    assert page.locator("#chat-messages").get_attribute("data-has-older") == "false"


def test_an_incoming_message_appears_within_a_poll(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, conversation_id = conversation_with(live_app, 3)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    expect(page.locator(".msg")).to_have_count(3)

    incoming(live_app, conversation_id, "Chào bạn, Astro đây.")

    expect(page.locator(".msg.in .bubble")).to_have_text("Chào bạn, Astro đây.", timeout=6500)
    expect(page.get_by_text("Chào bạn, Astro đây.")).to_be_in_viewport()
    expect(page.locator("[data-chat-new]")).to_be_hidden()


def test_while_reading_older_messages_a_button_points_to_the_new_one(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, conversation_id = conversation_with(live_app, 50)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    page.locator("#chat-scroll").evaluate("el => { el.scrollTop = 200; }")

    incoming(live_app, conversation_id, "Tin mới đây")

    button = page.locator("[data-chat-new]")
    expect(button).to_be_visible(timeout=6500)
    button.click()
    expect(page.get_by_text("Tin mới đây")).to_be_in_viewport()
    expect(button).to_be_hidden()
