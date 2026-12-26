"""Chat shows "đang trả lời" while the other side works on a message (SPEC-chat-typing-picker A).

A handler that never answers stands in for Muse: messages stay "sending" until the test answers
through the chat contract itself (add_incoming, set_delivery), like muse-bridge does.
"""

import re
from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from playwright.sync_api import Locator, Page, Route, expect
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat.models import Message
from app.modules.chat.service import (
    add_incoming,
    create_conversation,
    register_outgoing_handler,
    register_retry_handler,
    set_delivery,
)
from tests.browser.conftest import PASSWORD
from tests.conftest import create_user

pytestmark = pytest.mark.browser

TYPING = "#chat-messages [data-chat-typing]"
ANSWER_WAIT_MS = 8_000  # one poll (5 s) at most, when poll_now lands on a poll already running


@pytest.fixture
def answering() -> Iterator[set[int]]:
    """Conversation ids put in this set get a handler (and a retry handler) that keeps their
    messages "sending"; the test answers in its place."""
    ours: set[int] = set()

    def applies(_db: Session, conversation_id: int) -> bool:
        return conversation_id in ours

    undo = [
        register_outgoing_handler(lambda _message: None, applies),
        register_retry_handler(lambda _message: None, applies),
    ]
    yield ours
    for step in undo:
        step()


def open_chat(
    page_as: Callable[..., Page], live_app: FastAPI, answered: set[int] | None = None
) -> tuple[Page, int]:
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        conversation_id = create_conversation(db, user.id).id
    if answered is not None:
        answered.add(conversation_id)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    return page, conversation_id


def send(page: Page, text: str) -> None:
    page.get_by_role("textbox", name="Nhắn tin").fill(text)
    page.get_by_role("button", name="Gửi").click()
    expect(page.locator("#chat-messages .msg.out .bubble").last).to_have_text(text)


def poll_now(page: Page) -> None:
    """Ask for news now instead of waiting for the next 5 s poll."""
    page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")


def outgoing_ids(live_app: FastAPI, conversation_id: int) -> list[int]:
    with live_app.state.sessionmaker() as db:
        stmt = select(Message.id).where(
            Message.conversation_id == conversation_id, Message.direction == "out"
        )
        return list(db.scalars(stmt.order_by(Message.id)))


def answer(live_app: FastAPI, conversation_id: int, message_id: int, text: str) -> None:
    """What muse-bridge does when a job is done: the reply comes in, the message is sent."""
    with live_app.state.sessionmaker() as db:
        add_incoming(db, conversation_id, body=text)
        set_delivery(db, message_id, "sent")


def fail(live_app: FastAPI, message_id: int, error: str) -> None:
    with live_app.state.sessionmaker() as db:
        set_delivery(db, message_id, "failed", error=error)


def last_row(page: Page) -> Locator:
    return page.locator("#chat-messages > *").last


def test_the_typing_row_shows_while_waiting_and_goes_when_the_answer_comes(
    page_as: Callable[..., Page], live_app: FastAPI, answering: set[int]
) -> None:
    page, conversation_id = open_chat(page_as, live_app, answering)
    typing = page.locator(TYPING)

    send(page, "Tạo một ảnh")

    expect(typing).to_have_count(1)
    expect(typing).to_be_visible()
    expect(typing).to_have_attribute("role", "status")
    expect(typing).to_contain_text("Đang trả lời")
    expect(last_row(page)).to_have_attribute("data-chat-typing", "")
    dots = typing.locator(".bubble").bounding_box()
    mine = page.locator("#chat-messages .msg.out .bubble").bounding_box()
    assert dots is not None and mine is not None
    assert dots["x"] + dots["width"] < mine["x"]  # on the left, the side answers come from

    (message_id,) = outgoing_ids(live_app, conversation_id)
    answer(live_app, conversation_id, message_id, "Ảnh đây")
    poll_now(page)

    expect(page.locator("#chat-messages .msg.in .bubble")).to_have_text(
        "Ảnh đây", timeout=ANSWER_WAIT_MS
    )
    expect(typing).to_have_count(0, timeout=ANSWER_WAIT_MS)
    expect(page.locator(f'#msg-{message_id}[data-status="sent"]')).to_have_count(1)
    expect(page.locator("#chat-messages .msg[data-message-id]")).to_have_count(2)


def test_a_failed_message_takes_the_typing_row_away(
    page_as: Callable[..., Page], live_app: FastAPI, answering: set[int]
) -> None:
    page, conversation_id = open_chat(page_as, live_app, answering)
    send(page, "Tạo một video")
    expect(page.locator(TYPING)).to_have_count(1)

    (message_id,) = outgoing_ids(live_app, conversation_id)
    fail(live_app, message_id, "Muse từ chối")
    poll_now(page)

    expect(page.locator(f"#msg-{message_id} .msg-err")).to_contain_text(
        "Muse từ chối", timeout=ANSWER_WAIT_MS
    )
    expect(page.locator(TYPING)).to_have_count(0)


def test_one_row_for_two_messages_and_it_stays_last(
    page_as: Callable[..., Page], live_app: FastAPI, answering: set[int]
) -> None:
    page, conversation_id = open_chat(page_as, live_app, answering)
    send(page, "Tin một")
    send(page, "Tin hai")
    expect(page.locator(TYPING)).to_have_count(1)
    expect(last_row(page)).to_have_attribute("data-chat-typing", "")

    first, _second = outgoing_ids(live_app, conversation_id)
    answer(live_app, conversation_id, first, "Trả lời tin một")
    poll_now(page)

    expect(page.locator("#chat-messages .msg.in .bubble")).to_have_text(
        "Trả lời tin một", timeout=ANSWER_WAIT_MS
    )
    expect(page.locator(f'#msg-{first}[data-status="sent"]')).to_have_count(
        1, timeout=ANSWER_WAIT_MS
    )
    # the second message is still being worked on: the row is still there, under the answer
    expect(page.locator(TYPING)).to_have_count(1)
    expect(last_row(page)).to_have_attribute("data-chat-typing", "")


def test_the_row_is_back_after_a_reload(
    page_as: Callable[..., Page], live_app: FastAPI, answering: set[int]
) -> None:
    page, _conversation_id = open_chat(page_as, live_app, answering)
    send(page, "Chờ một chút")

    page.reload()

    expect(page.locator(TYPING)).to_have_count(1)
    expect(last_row(page)).to_have_attribute("data-chat-typing", "")


def test_no_row_when_nobody_answers(page_as: Callable[..., Page], live_app: FastAPI) -> None:
    page, _conversation_id = open_chat(page_as, live_app)

    send(page, "Chỉ lưu thôi")

    expect(page.locator("#chat-messages .msg.out").last).to_have_attribute("data-status", "saved")
    page.wait_for_timeout(300)
    expect(page.locator(TYPING)).to_have_count(0)
    page.reload()
    expect(page.locator("#chat-messages .msg.out")).to_have_count(1)
    expect(page.locator(TYPING)).to_have_count(0)


# ----- A2: "Gửi lại", following the row down, the Send button while the server answers -----


def test_gui_lai_brings_the_row_back(
    page_as: Callable[..., Page], live_app: FastAPI, answering: set[int]
) -> None:
    page, conversation_id = open_chat(page_as, live_app, answering)
    send(page, "Thử lại nhé")
    (message_id,) = outgoing_ids(live_app, conversation_id)
    fail(live_app, message_id, "Hết lượt")
    poll_now(page)
    retry = page.locator(f"#msg-{message_id}").get_by_role("button", name="Gửi lại")
    expect(retry).to_be_visible(timeout=ANSWER_WAIT_MS)
    expect(page.locator(TYPING)).to_have_count(0)

    retry.click()

    expect(page.locator(f'#msg-{message_id}[data-status="sending"]')).to_have_count(1)
    expect(page.locator(TYPING)).to_have_count(1)
    expect(last_row(page)).to_have_attribute("data-chat-typing", "")


def fill_with_messages(live_app: FastAPI, conversation_id: int, count: int) -> None:
    with live_app.state.sessionmaker() as db:
        for n in range(count):
            add_incoming(db, conversation_id, body=f"Tin cũ {n}\n" * 3)


def scroll_gap(page: Page) -> float:
    """How far the chat is from its bottom."""
    return page.evaluate(
        "() => { const s = document.getElementById('chat-scroll');"
        " return s.scrollHeight - s.scrollTop - s.clientHeight; }"
    )


def test_the_row_is_scrolled_into_view_only_from_the_bottom(
    page_as: Callable[..., Page], live_app: FastAPI, answering: set[int]
) -> None:
    page, conversation_id = open_chat(page_as, live_app, answering)
    fill_with_messages(live_app, conversation_id, 30)
    page.reload()
    expect(page.locator("#chat-messages .msg.in")).to_have_count(30)
    send(page, "Ở đáy")
    expect(page.locator(TYPING)).to_be_in_viewport()
    (message_id,) = outgoing_ids(live_app, conversation_id)
    retry = page.locator(f"#msg-{message_id}").get_by_role("button", name="Gửi lại")

    def failed_again(error: str) -> None:
        fail(live_app, message_id, error)
        poll_now(page)
        expect(retry).to_be_visible(timeout=ANSWER_WAIT_MS)
        expect(page.locator(TYPING)).to_have_count(0)

    # at the bottom: the row coming back (Gửi lại) is scrolled into view
    failed_again("Hết lượt")
    page.evaluate("const s = document.getElementById('chat-scroll'); s.scrollTop = s.scrollHeight")
    retry.dispatch_event("click")  # a click() would scroll the button into view first
    expect(page.locator(TYPING)).to_have_count(1)
    page.wait_for_timeout(200)
    assert scroll_gap(page) < 2

    # reading older messages: it does not pull the chat down
    failed_again("Hết lượt lần nữa")
    page.evaluate("document.getElementById('chat-scroll').scrollTop = 400")
    retry.dispatch_event("click")
    expect(page.locator(TYPING)).to_have_count(1)
    page.wait_for_timeout(200)
    assert page.evaluate("document.getElementById('chat-scroll').scrollTop") == 400


def test_the_send_button_spins_while_the_server_answers(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    page, conversation_id = open_chat(page_as, live_app)
    button = page.locator(".composer-send")
    held: list[Route] = []  # the send stays on hold until the test lets it through
    page.route(re.compile(rf"/chat/{conversation_id}/messages$"), lambda route: held.append(route))

    page.get_by_role("textbox", name="Nhắn tin").fill("Chậm thôi")
    page.get_by_role("button", name="Gửi").click()

    expect(button).to_have_class(re.compile(r"\bbusy\b"))
    expect(button).to_have_attribute("aria-busy", "true")
    expect(button).to_be_disabled()
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    held[0].continue_()
    expect(page.locator("#chat-messages .msg.out .bubble")).to_have_text("Chậm thôi")
    expect(button).not_to_have_class(re.compile(r"\bbusy\b"))
    expect(button).not_to_have_attribute("aria-busy", "true")
