"""muse-bridge C1-C2: handlers that take some conversations; a note under a message in progress."""

from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.chat import service
from app.modules.chat.models import Message
from app.modules.chat.service import (
    OutgoingMessage,
    create_conversation,
    register_outgoing_handler,
    set_delivery,
)
from app.modules.identity.models import User
from tests.integration.chat.conftest import add_message, member


@pytest.fixture
def picky() -> Iterator[tuple[list[OutgoingMessage], set[int]]]:
    """A handler that takes only the conversations in `chosen`."""
    received: list[OutgoingMessage] = []
    chosen: set[int] = set()
    unregister = register_outgoing_handler(received.append, applies=lambda db, cid: cid in chosen)
    yield received, chosen
    unregister()


def _send(client: TestClient, conversation_id: int, body: str) -> None:
    assert client.post(f"/chat/{conversation_id}/messages", data={"body": body}).status_code == 201


def test_a_conversation_the_handler_does_not_take_stays_saved(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session, picky
) -> None:
    received, chosen = picky
    owner = member(app)
    taken = create_conversation(db, owner.id)
    left = create_conversation(db, owner.id)
    chosen.add(taken.id)
    client = client_as(owner)

    _send(client, left.id, "chỉ lưu")
    _send(client, taken.id, "gửi đi")

    by_body = {m.body: m for m in db.query(Message).all()}
    assert by_body["chỉ lưu"].status == "saved"
    assert by_body["gửi đi"].status == "sending"
    assert [m.body for m in received] == ["gửi đi"]


def test_a_handler_without_applies_takes_every_conversation(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    received: list[OutgoingMessage] = []
    unregister = register_outgoing_handler(received.append)
    try:
        owner = member(app)
        conversation = create_conversation(db, owner.id)
        _send(client_as(owner), conversation.id, "ai cũng nhận")
    finally:
        unregister()

    assert [m.body for m in received] == ["ai cũng nhận"]
    assert received.append not in service.outgoing_handlers()


def test_the_note_is_kept_while_sending_and_cleared_after(app: FastAPI, db: Session) -> None:
    conversation = create_conversation(db, member(app).id)
    message = add_message(db, conversation, status="sending")

    set_delivery(db, message.id, "sending", note="Đang render · 45%")
    assert db.get(Message, message.id).delivery_note == "Đang render · 45%"
    set_delivery(db, message.id, "sending", note="x" * 300)
    assert len(db.get(Message, message.id).delivery_note) == 200
    set_delivery(db, message.id, "failed", error="hết lượt", note="bỏ qua")
    failed = db.get(Message, message.id)
    assert (failed.status, failed.error, failed.delivery_note) == ("failed", "hết lượt", None)


def test_the_note_shows_under_a_sending_message(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    message = add_message(db, conversation, status="sending")
    set_delivery(db, message.id, "sending", note="Đang đăng nhập Muse bằng a@gmail.com")

    html = client_as(owner).get(f"/chat/{conversation.id}").text

    assert '<p class="msg-note">Đang đăng nhập Muse bằng a@gmail.com</p>' in html
