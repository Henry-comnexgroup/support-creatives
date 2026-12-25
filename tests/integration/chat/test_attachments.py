from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat.models import Message
from app.modules.chat.service import MessageError, create_conversation, send_message
from app.modules.identity.models import User
from tests.integration.chat.conftest import member
from tests.integration.media.conftest import add_item

OpenClient = Callable[..., TestClient]


def video(db: Session, name: str = "clip.mp4") -> int:
    return add_item(db, name, kind="video", format="mp4", mime="video/mp4").id


def test_a_message_keeps_its_files_in_the_order_given(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    files = [add_item(db, "a.jpg").id, video(db), add_item(db, "b.jpg").id]

    message = send_message(db, owner.id, conversation.id, "", files)

    db.refresh(conversation)
    assert [link.media_id for link in message.media_links] == files
    assert [link.position for link in message.media_links] == [0, 1, 2]
    assert message.body == ""
    assert conversation.last_preview == "[2 ảnh, 1 video]"


def test_text_and_files_together_preview_the_text(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    send_message(db, owner.id, conversation.id, "xem lại nhé", [add_item(db).id])

    db.refresh(conversation)
    assert conversation.last_preview == "xem lại nhé"


def test_a_file_from_an_older_message_can_be_sent_again(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    clip = video(db)
    send_message(db, owner.id, conversation.id, "bản đầu", [clip])

    again = send_message(db, owner.id, conversation.id, "sửa chỗ lưng", [clip, clip])

    assert [link.media_id for link in again.media_links] == [clip]


def test_ten_files_at_most_and_all_must_be_in_the_store(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    ten = [add_item(db, f"{n}.jpg").id for n in range(10)]
    send_message(db, owner.id, conversation.id, "", ten)

    with pytest.raises(MessageError) as too_many:
        send_message(db, owner.id, conversation.id, "", [*ten, add_item(db, "x.jpg").id])
    with pytest.raises(MessageError) as missing:
        send_message(db, owner.id, conversation.id, "", [ten[0], 999_999])

    assert str(too_many.value) == "Mỗi tin tối đa 10 tệp."
    assert str(missing.value) == "Có tệp không còn trong kho media."


def test_the_route_takes_the_files_as_repeated_media_ids(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    client = client_as(owner)
    conversation = create_conversation(db, owner.id)
    files = [add_item(db, "a.jpg").id, video(db)]

    response = client.post(
        f"/chat/{conversation.id}/messages", data={"body": "", "media_ids": [str(n) for n in files]}
    )

    message = db.scalars(select(Message).where(Message.conversation_id == conversation.id)).one()
    assert response.status_code == 201
    assert [link.media_id for link in message.media_links] == files


def test_the_route_refuses_eleven_files_or_an_unknown_one(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    client = client_as(owner)
    conversation = create_conversation(db, owner.id)
    eleven = [str(add_item(db, f"{n}.jpg").id) for n in range(11)]
    url = f"/chat/{conversation.id}/messages"

    assert client.post(url, data={"media_ids": eleven}).status_code == 422
    assert client.post(url, data={"media_ids": ["999999"]}).status_code == 422
    assert client.post(url, data={"media_ids": ["abc"]}).status_code == 422


def test_files_need_media_upload_text_does_not(
    client_with: OpenClient, app: FastAPI, db: Session
) -> None:
    chatter = client_with("chat.use", "media.view")
    page = chatter.get("/chat")
    conversation_id = int(
        chatter.post("/chat", follow_redirects=False).headers["location"].split("/")[-1]
    )
    url = f"/chat/{conversation_id}/messages"

    assert "data-composer-add" not in chatter.get(f"/chat/{conversation_id}").text
    assert chatter.post(url, data={"body": "chỉ chữ"}).status_code == 201
    assert chatter.post(url, data={"media_ids": [str(add_item(db).id)]}).status_code == 403
    assert page.status_code == 200


def test_who_may_upload_gets_the_plus_button(
    app: FastAPI, client_as: Callable[[User], TestClient], db: Session
) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    html = client_as(owner).get(f"/chat/{conversation.id}").text

    assert "data-composer-add" in html
    assert 'accept="image/*,video/*"' in html
    assert "/static/js/media.js" in html
