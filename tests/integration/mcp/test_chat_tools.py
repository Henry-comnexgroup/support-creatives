"""Chat tools: only the caller's conversations; sending as on /chat; waiting for what comes back."""

import threading
import time
from collections.abc import Iterator

import pytest
from fastapi import FastAPI

from app.modules.chat import service as chat_service
from app.modules.mcp.tools import chat as chat_tools
from tests.conftest import MakeUser
from tests.integration.mcp.conftest import TokenFor
from tests.integration.media.conftest import add_item
from tests.support.mcp_client import McpTestClient, error_text


@pytest.fixture(autouse=True)
def _fast_polls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(chat_tools, "POLL_SECONDS", 0.05)


@pytest.fixture
def handled(app: FastAPI) -> Iterator[list[int]]:
    """A send/receive module that takes every conversation; collects the message ids it gets."""
    received: list[int] = []
    unregister = chat_service.register_outgoing_handler(lambda m: received.append(m.id))
    yield received
    unregister()


def test_conversations_are_the_callers_own(
    app: FastAPI, token_for: TokenFor, make_user: MakeUser
) -> None:
    _, token = token_for("chat.use")
    other = make_user()
    with app.state.sessionmaker() as db:
        theirs = chat_service.create_conversation(db, other.id, "Của người khác")
    with McpTestClient(app, token) as mcp:
        first = mcp.data("create_conversation")
        named = mcp.data("create_conversation", {"title": "Video áo"})
        listed = mcp.data("list_conversations")
        duplicate = mcp.call("create_conversation", {"title": "video áo"})
        blank = mcp.call("create_conversation", {"title": "  "})
        foreign = mcp.call("get_messages", {"conversation_id": theirs.id})
    assert first["title"] == "Hội thoại 1"
    assert named["title"] == "Video áo"
    assert [c["id"] for c in listed["conversations"]] == [named["id"], first["id"]]
    assert listed["has_more"] is False
    assert "Bạn đã có hội thoại tên này" in error_text(duplicate)
    assert "Tên hội thoại không được để trống." in error_text(blank)
    assert foreign.is_error and "Không tìm thấy hội thoại" in error_text(foreign)


def test_send_message_saves_it_like_the_chat_screen(app: FastAPI, token_for: TokenFor) -> None:
    user, token = token_for("chat.use", "media.upload")
    with app.state.sessionmaker() as db:
        conversation = chat_service.create_conversation(db, user.id)
        photo = add_item(db, "mau.jpg")
    with McpTestClient(app, token) as mcp:
        sent = mcp.data(
            "send_message",
            {"conversation_id": conversation.id, "text": "Tạo video", "media_ids": [photo.id]},
        )
        listed = mcp.data("get_messages", {"conversation_id": conversation.id})
    assert sent["direction"] == "out"
    assert sent["status"] == "saved"
    assert sent["media_ids"] == [photo.id]
    assert [m["id"] for m in listed["messages"]] == [sent["id"]]
    assert listed["last_id"] == sent["id"]
    with app.state.sessionmaker() as db:
        on_screen = chat_service.recent_messages(db, user.id, conversation.id)
    assert [m.body for m in on_screen] == ["Tạo video"]


def test_files_need_media_upload(app: FastAPI, token_for: TokenFor) -> None:
    user, token = token_for("chat.use")
    with app.state.sessionmaker() as db:
        conversation = chat_service.create_conversation(db, user.id)
        photo = add_item(db, "mau.jpg")
    with McpTestClient(app, token) as mcp:
        refused = mcp.call(
            "send_message",
            {"conversation_id": conversation.id, "text": "x", "media_ids": [photo.id]},
        )
        empty = mcp.call("send_message", {"conversation_id": conversation.id, "text": "  "})
    assert "Bạn không có quyền dùng tool này." in error_text(refused)
    assert "Tin nhắn trống" in error_text(empty)


def test_a_send_module_gets_the_message(
    app: FastAPI, token_for: TokenFor, handled: list[int]
) -> None:
    user, token = token_for("chat.use")
    with app.state.sessionmaker() as db:
        conversation = chat_service.create_conversation(db, user.id)
    with McpTestClient(app, token) as mcp:
        sent = mcp.data("send_message", {"conversation_id": conversation.id, "text": "Đi"})
        deadline = time.monotonic() + 5
        while not handled and time.monotonic() < deadline:
            time.sleep(0.02)
    assert sent["status"] == "sending"
    assert handled == [sent["id"]]


def _later(seconds: float, action) -> threading.Thread:  # type: ignore[no-untyped-def]
    def run() -> None:
        time.sleep(seconds)
        action()

    thread = threading.Thread(target=run)
    thread.start()
    return thread


def test_wait_returns_as_soon_as_a_message_comes_in(
    app: FastAPI, token_for: TokenFor, handled: list[int]
) -> None:
    user, token = token_for("chat.use")
    with app.state.sessionmaker() as db:
        conversation = chat_service.create_conversation(db, user.id)

    def reply() -> None:
        with app.state.sessionmaker() as db:
            chat_service.add_incoming(db, conversation.id, body="Video xong", external_id="v1")

    with McpTestClient(app, token) as mcp:
        sent = mcp.data("send_message", {"conversation_id": conversation.id, "text": "Đi"})
        thread = _later(0.3, reply)
        started = time.monotonic()
        waited = mcp.data(
            "wait_for_messages",
            {"conversation_id": conversation.id, "after_id": sent["id"], "timeout_sec": 30},
        )
        thread.join()
    assert time.monotonic() - started < 10
    assert waited["timed_out"] is False
    assert [m["text"] for m in waited["messages"]] == ["Video xong"]
    assert waited["messages"][0]["direction"] == "in"
    assert waited["last_id"] == waited["messages"][0]["id"]


def test_wait_returns_when_a_sent_message_fails_and_shows_notes_meanwhile(
    app: FastAPI, token_for: TokenFor, handled: list[int]
) -> None:
    user, token = token_for("chat.use")
    with app.state.sessionmaker() as db:
        conversation = chat_service.create_conversation(db, user.id)
    with McpTestClient(app, token) as mcp:
        sent = mcp.data("send_message", {"conversation_id": conversation.id, "text": "Đi"})
        with app.state.sessionmaker() as db:
            chat_service.set_delivery(db, sent["id"], "sending", note="Đang render · 45%")
        noted = mcp.data(
            "wait_for_messages",
            {"conversation_id": conversation.id, "after_id": sent["id"], "timeout_sec": 0},
        )

        def fail() -> None:
            with app.state.sessionmaker() as db:
                chat_service.set_delivery(db, sent["id"], "failed", error="Hết lượt tuần")

        thread = _later(0.3, fail)
        failed = mcp.data(
            "wait_for_messages",
            {"conversation_id": conversation.id, "after_id": sent["id"], "timeout_sec": 30},
        )
        thread.join()
    assert noted["timed_out"] is True
    assert noted["messages"] == [] and noted["updated"] == []
    assert [(m["id"], m["note"]) for m in noted["pending"]] == [(sent["id"], "Đang render · 45%")]
    assert failed["timed_out"] is False
    assert [(m["id"], m["status"], m["error"]) for m in failed["updated"]] == [
        (sent["id"], "failed", "Hết lượt tuần")
    ]
    assert failed["pending"] == []


def test_wait_answers_at_once_when_the_awaited_message_already_finished(
    app: FastAPI, token_for: TokenFor, handled: list[int]
) -> None:
    user, token = token_for("chat.use")
    with app.state.sessionmaker() as db:
        conversation = chat_service.create_conversation(db, user.id)
    with McpTestClient(app, token) as mcp:
        sent = mcp.data("send_message", {"conversation_id": conversation.id, "text": "Đi"})
        with app.state.sessionmaker() as db:
            chat_service.set_delivery(db, sent["id"], "failed", error="Hết lượt tuần")
        started = time.monotonic()
        waited = mcp.data(
            "wait_for_messages",
            {"conversation_id": conversation.id, "after_id": sent["id"], "timeout_sec": 60},
        )
    assert time.monotonic() - started < 10
    assert waited["timed_out"] is False
    assert [(m["id"], m["status"]) for m in waited["updated"]] == [(sent["id"], "failed")]


def test_wait_caps_the_timeout_and_checks_the_conversation(
    app: FastAPI, token_for: TokenFor, make_user: MakeUser
) -> None:
    _, token = token_for("chat.use")
    other = make_user()
    with app.state.sessionmaker() as db:
        theirs = chat_service.create_conversation(db, other.id)
    with McpTestClient(app, token) as mcp:
        foreign = mcp.call(
            "wait_for_messages", {"conversation_id": theirs.id, "after_id": 0, "timeout_sec": 0}
        )
    assert foreign.is_error and "Không tìm thấy hội thoại" in error_text(foreign)
    assert chat_tools.MAX_WAIT_SECONDS == 50
    assert chat_tools.DEFAULT_WAIT_SECONDS == 45
