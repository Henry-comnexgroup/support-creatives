"""muse-bridge C3-C5: refresh of messages in progress, "Gửi lại", tools in the chat header."""

from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import DictLoader
from sqlalchemy.orm import Session

from app.modules.chat import service
from app.modules.chat.models import Message
from app.modules.chat.service import (
    OutgoingMessage,
    create_conversation,
    register_conversation_tool,
    register_retry_handler,
    set_delivery,
)
from app.modules.identity.models import User
from tests.integration.chat.conftest import add_message, member


@pytest.fixture
def retried() -> Iterator[list[OutgoingMessage]]:
    received: list[OutgoingMessage] = []
    unregister = register_retry_handler(received.append)
    yield received
    unregister()


def test_state_returns_the_callers_outgoing_messages_as_html(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    sending = add_message(db, conversation, "đang gửi", status="sending")
    set_delivery(db, sending.id, "sending", note="Đang render · 45%")
    done = add_message(db, conversation, "xong", status="sent")
    incoming = add_message(db, conversation, "video", direction="in", status=None)
    client = client_as(owner)

    url = f"/chat/{conversation.id}/messages/state?ids={sending.id},{done.id},{incoming.id},abc"
    html = client.get(url).text

    assert f'id="msg-{sending.id}"' in html and 'data-status="sending"' in html
    assert "Đang render · 45%" in html
    assert f'id="msg-{done.id}"' in html and 'data-status="sent"' in html
    assert f'id="msg-{incoming.id}"' not in html
    assert "chat-sep" not in html  # re-rendered in place: no time mark
    stranger = client_as(member(app))
    assert stranger.get(url).status_code == 404


def test_a_failed_message_offers_gui_lai_only_with_a_retry_handler(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    add_message(db, conversation, "lỗi", status="failed", error="hết lượt")
    client = client_as(owner)

    assert "Gửi lại" not in client.get(f"/chat/{conversation.id}").text
    unregister = register_retry_handler(lambda message: None)
    try:
        assert ">Gửi lại</button>" in client.get(f"/chat/{conversation.id}").text
    finally:
        unregister()


def test_gui_lai_puts_the_message_back_and_calls_the_retry_handler(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session, retried
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    message = add_message(db, conversation, "cảnh A", status="failed", error="hết lượt")

    response = client_as(owner).post(f"/chat/{conversation.id}/messages/{message.id}/retry")

    assert response.status_code == 200
    assert 'data-status="sending"' in response.text
    db.expire_all()
    again = db.get(Message, message.id)
    assert (again.status, again.error) == ("sending", None)
    assert [m.body for m in retried] == ["cảnh A"]


def test_gui_lai_refuses_what_it_cannot_resend(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    failed = add_message(db, conversation, "lỗi", status="failed")
    sent = add_message(db, conversation, "xong", status="sent")
    client = client_as(owner)

    assert client.post(f"/chat/{conversation.id}/messages/{failed.id}/retry").status_code == 404
    unregister = register_retry_handler(lambda message: None)
    try:
        assert client.post(f"/chat/{conversation.id}/messages/{sent.id}/retry").status_code == 404
        stranger = client_as(member(app))
        path = f"/chat/{conversation.id}/messages/{failed.id}/retry"
        assert stranger.post(path).status_code == 404
    finally:
        unregister()


def test_a_retry_handler_that_raises_marks_the_message_failed(app: FastAPI, db: Session) -> None:
    def broken(message: OutgoingMessage) -> None:
        raise RuntimeError("tool-muse không chạy")

    owner = member(app)
    conversation = create_conversation(db, owner.id)
    message = add_message(db, conversation, "x", status="failed")
    unregister = register_retry_handler(broken)
    try:
        service.retry_message(db, owner.id, conversation.id, message.id)
        service.retry_delivery(app.state.sessionmaker, message.id)
    finally:
        unregister()
    db.expire_all()
    assert (db.get(Message, message.id).status, db.get(Message, message.id).error) == (
        "failed",
        "tool-muse không chạy",
    )


def test_a_registered_tool_shows_in_the_conversation_header(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    app.state.templates.env.loader.loaders.append(
        DictLoader({"test/_tool.html": '<span id="tool-{{ conversation.id }}">công cụ</span>'})
    )
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    unregister = register_conversation_tool("test/_tool.html")
    try:
        html = client_as(owner).get(f"/chat/{conversation.id}").text
    finally:
        unregister()

    assert f'<span id="tool-{conversation.id}">công cụ</span>' in html
    assert '<div class="chat-tools">' in html
    assert "test/_tool.html" not in service.conversation_tools()
