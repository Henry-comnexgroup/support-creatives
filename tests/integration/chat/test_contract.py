from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.chat import service
from app.modules.chat.models import Message
from app.modules.chat.service import (
    MessageError,
    OutgoingMessage,
    add_incoming,
    create_conversation,
    register_outgoing_handler,
    send_message,
    set_delivery,
)
from app.modules.identity.models import User
from tests.integration.chat.conftest import member
from tests.integration.media.conftest import add_item


@pytest.fixture
def handled() -> Iterator[list[OutgoingMessage]]:
    """A send/receive module that records what it was asked to send."""
    received: list[OutgoingMessage] = []
    unregister = register_outgoing_handler(received.append)
    yield received
    unregister()


def test_without_a_handler_a_message_stays_saved(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    client_as(owner).post(f"/chat/{conversation.id}/messages", data={"body": "chỉ lưu"})

    message = db.query(Message).filter_by(conversation_id=conversation.id).one()
    assert message.status == "saved"


def test_a_handler_gets_each_saved_message_once_with_its_files(
    app: FastAPI,
    client_as: Callable[[User], TestClient],
    db: Session,
    handled: list[OutgoingMessage],
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    photo = add_item(db, "áo.jpg")

    response = client_as(owner).post(
        f"/chat/{conversation.id}/messages", data={"body": "gửi đi", "media_ids": [str(photo.id)]}
    )

    message = db.query(Message).filter_by(conversation_id=conversation.id).one()
    assert response.status_code == 201
    assert len(handled) == 1
    sent = handled[0]
    assert (sent.id, sent.conversation_id, sent.owner_id, sent.body) == (
        message.id,
        conversation.id,
        owner.id,
        "gửi đi",
    )
    assert [item.id for item in sent.media] == [photo.id]
    assert message.status == "sending"  # set before the handler runs; the module moves it on


def test_a_failing_handler_marks_the_message_failed_and_the_send_still_succeeds(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    def broken(message: OutgoingMessage) -> None:
        raise ConnectionError("kênh bên kia không trả lời")

    unregister = register_outgoing_handler(broken)
    try:
        response = client_as(owner).post(f"/chat/{conversation.id}/messages", data={"body": "thử"})
    finally:
        unregister()

    message = db.query(Message).filter_by(conversation_id=conversation.id).one()
    db.refresh(message)
    page = client_as(owner).get(f"/chat/{conversation.id}").text
    assert response.status_code == 201
    assert (message.status, message.error) == ("failed", "kênh bên kia không trả lời")
    assert "Gửi lỗi: kênh bên kia không trả lời" in page


def test_set_delivery_moves_the_status_and_records_the_other_sides_id(
    app: FastAPI, db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    message = send_message(db, owner.id, conversation.id, "đi nào")

    set_delivery(db, message.id, "sent", external_id="ext-42")

    db.refresh(message)
    assert (message.status, message.external_id, message.error) == ("sent", "ext-42", None)
    with pytest.raises(ValueError, match="Trạng thái"):
        set_delivery(db, message.id, "lost")


def test_set_delivery_is_for_outgoing_messages_only(app: FastAPI, db: Session) -> None:
    conversation = create_conversation(db, member(app).id)
    incoming = add_incoming(db, conversation.id, body="chào")
    assert incoming is not None

    with pytest.raises(ValueError, match="tin gửi"):
        set_delivery(db, incoming.id, "sent")
    with pytest.raises(service.ChatNotFoundError):
        set_delivery(db, 999_999, "sent")


def test_an_incoming_message_lands_on_the_left_with_its_files_and_moves_the_conversation(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    clip = add_item(db, "bản sửa.mp4", kind="video", format="mp4", mime="video/mp4")
    when = datetime(2026, 12, 25, 2, 21, tzinfo=UTC)

    message = add_incoming(
        db,
        conversation.id,
        body="Sửa xong rồi nhé",
        media_ids=[clip.id],
        external_id="x1",
        created_at=when,
    )

    db.refresh(conversation)
    assert message is not None
    assert (message.direction, message.status, message.created_at) == ("in", None, when)
    assert [link.media_id for link in message.media_links] == [clip.id]
    assert conversation.last_preview == "Sửa xong rồi nhé"
    assert 'class="msg in"' in client_as(owner).get(f"/chat/{conversation.id}").text


def test_the_same_incoming_message_twice_is_kept_once(app: FastAPI, db: Session) -> None:
    conversation = create_conversation(db, member(app).id)

    first = add_incoming(db, conversation.id, body="một lần", external_id="dup")
    again = add_incoming(db, conversation.id, body="một lần", external_id="dup")

    assert first is not None and again is None
    assert db.query(Message).filter_by(conversation_id=conversation.id).count() == 1


def test_an_incoming_message_needs_text_or_files_and_a_real_conversation(
    app: FastAPI, db: Session
) -> None:
    conversation = create_conversation(db, member(app).id)

    with pytest.raises(MessageError):
        add_incoming(db, conversation.id, body="  ")
    with pytest.raises(service.ChatNotFoundError):
        add_incoming(db, 999_999, body="ai đó")


def test_unregistering_stops_the_calls(app: FastAPI, db: Session) -> None:
    calls: list[OutgoingMessage] = []
    unregister = register_outgoing_handler(calls.append)
    unregister()
    unregister()  # twice is harmless

    assert calls.append not in service.outgoing_handlers()  # other modules (muse-bridge) may stay
