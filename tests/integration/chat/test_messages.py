import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.chat import service
from app.modules.chat.service import MessageError, create_conversation, send_message
from app.modules.identity import clock
from app.modules.identity.models import User
from tests.integration.chat.conftest import add_message, member


def messages_in(html: str) -> list[tuple[str, int]]:
    return [(d, int(n)) for d, n in re.findall(r'class="msg (out|in)" id="msg-(\d+)"', html)]


@pytest.fixture
def owner_client(app: FastAPI, client_as: Callable[[User], TestClient]) -> tuple[User, TestClient]:
    user = member(app)
    return user, client_as(user)


def test_sending_saves_the_message_and_updates_the_conversation(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    message = send_message(db, owner.id, conversation.id, "  hello muse \r\n")

    db.refresh(conversation)
    assert (message.direction, message.status, message.body) == ("out", "saved", "hello muse")
    assert message.sender_user_id == owner.id
    assert conversation.last_message_at == message.created_at
    assert conversation.last_preview == "hello muse"
    assert conversation.title == "Hội thoại 1"  # the title never follows the messages


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ("", "Tin nhắn trống: hãy gõ chữ hoặc đính kèm ảnh, video."),
        (" \n\t ", "Tin nhắn trống: hãy gõ chữ hoặc đính kèm ảnh, video."),
        ("x" * 20_001, "Tin nhắn tối đa 20.000 ký tự."),
    ],
)
def test_an_empty_or_too_long_message_is_refused(
    app: FastAPI, db: Session, body: str, error: str
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    with pytest.raises(MessageError) as caught:
        send_message(db, owner.id, conversation.id, body)

    assert str(caught.value) == error


def test_twenty_thousand_characters_is_fine(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    assert len(send_message(db, owner.id, conversation.id, "x" * 20_000).body) == 20_000


def test_sending_into_someone_elses_conversation_is_refused(app: FastAPI, db: Session) -> None:
    conversation = create_conversation(db, member(app).id)

    with pytest.raises(service.ChatNotFoundError):
        send_message(db, member(app).id, conversation.id, "xin chào")


def test_the_send_route_answers_the_new_bubble(
    owner_client: tuple[User, TestClient], db: Session
) -> None:
    owner, client = owner_client
    conversation = create_conversation(db, owner.id)

    response = client.post(f"/chat/{conversation.id}/messages", data={"body": "hello muse"})

    assert response.status_code == 201
    assert "<html" not in response.text
    assert len(messages_in(response.text)) == 1
    assert '<div class="bubble"' in response.text and ">hello muse</div>" in response.text
    assert 'class="chat-sep"' in response.text  # the first message gets a time mark


def test_text_is_shown_as_typed_never_as_html(
    owner_client: tuple[User, TestClient], db: Session
) -> None:
    owner, client = owner_client
    conversation = create_conversation(db, owner.id)

    response = client.post(
        f"/chat/{conversation.id}/messages",
        data={"body": "<b>đậm</b> <script>alert(1)</script>\ndòng hai"},
    )

    assert "<b>đậm</b>" not in response.text and "<script>alert" not in response.text
    assert "&lt;b&gt;đậm&lt;/b&gt;" in response.text
    assert "\ndòng hai</div>" in response.text


def test_a_refused_message_answers_422_with_the_reason(
    owner_client: tuple[User, TestClient], db: Session
) -> None:
    owner, client = owner_client
    conversation = create_conversation(db, owner.id)

    response = client.post(f"/chat/{conversation.id}/messages", data={"body": "   "})

    assert response.status_code == 422
    assert response.json() == {"error": "Tin nhắn trống: hãy gõ chữ hoặc đính kèm ảnh, video."}


def test_the_page_shows_messages_in_order_on_their_side(
    owner_client: tuple[User, TestClient], db: Session
) -> None:
    owner, client = owner_client
    conversation = create_conversation(db, owner.id)
    first = send_message(db, owner.id, conversation.id, "một")
    reply = add_message(db, conversation, "hai", direction="in", status=None)
    last = send_message(db, owner.id, conversation.id, "ba")

    html = client.get(f"/chat/{conversation.id}").text

    assert messages_in(html) == [("out", first.id), ("in", reply.id), ("out", last.id)]
    assert "Chưa có tin nhắn" not in html


def test_time_marks_after_a_fifteen_minute_pause(
    owner_client: tuple[User, TestClient], db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, client = owner_client
    conversation = create_conversation(db, owner.id)
    start = datetime(2026, 12, 25, 2, 0, tzinfo=UTC)  # 09:00 in Vietnam
    for minutes, text in ((0, "a"), (10, "b"), (30, "c")):
        monkeypatch.setattr(clock, "now", lambda m=minutes: start + timedelta(minutes=m))
        send_message(db, owner.id, conversation.id, text)
    monkeypatch.setattr(clock, "now", lambda: start + timedelta(hours=1))

    html = client.get(f"/chat/{conversation.id}").text

    assert re.findall(r'<div class="chat-sep"><span>([^<]+)</span>', html) == ["09:00", "09:30"]


def test_the_page_opens_on_the_fifty_newest(
    owner_client: tuple[User, TestClient], db: Session
) -> None:
    owner, client = owner_client
    conversation = create_conversation(db, owner.id)
    sent = [send_message(db, owner.id, conversation.id, f"tin {n}") for n in range(55)]

    shown = messages_in(client.get(f"/chat/{conversation.id}").text)

    assert [n for _, n in shown] == [m.id for m in sent[5:]]


def test_the_list_moves_the_conversation_up_with_its_last_message(
    owner_client: tuple[User, TestClient], db: Session
) -> None:
    owner, client = owner_client
    older = create_conversation(db, owner.id)
    create_conversation(db, owner.id)
    client.post(f"/chat/{older.id}/messages", data={"body": "vẫn ở đây"})

    sidebar = client.get(f"/chat/_sidebar?current={older.id}").text

    assert sidebar.index(f'href="/chat/{older.id}"') < sidebar.index("Hội thoại 2")
    assert "vẫn ở đây" in sidebar
