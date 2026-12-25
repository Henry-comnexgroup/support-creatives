"""D28: the owner deletes a conversation with its messages; the files stay in the store."""

from collections.abc import Callable

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.chat.models import Conversation, Message, MessageMedia
from app.modules.chat.service import (
    ChatNotFoundError,
    create_conversation,
    delete_conversation,
    send_message,
    set_delivery,
)
from app.modules.identity.models import User
from app.modules.media.models import MediaItem
from tests.integration.chat.conftest import member
from tests.integration.media.conftest import add_item

OpenAs = Callable[[User], TestClient]


def count(db: Session, model: type, *where: object) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def test_deleting_takes_the_messages_and_links_but_not_the_files(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    other = create_conversation(db, owner.id)
    files = [add_item(db, "a.jpg").id, add_item(db, "b.jpg").id]
    send_message(db, owner.id, conversation.id, "một", [files[0]])
    send_message(db, owner.id, conversation.id, "hai", files)
    send_message(db, owner.id, conversation.id, "ba", [])
    send_message(db, owner.id, other.id, "khác", [files[0]])
    gone = conversation.id

    title = delete_conversation(db, owner.id, gone)

    db.expire_all()
    assert title == "Hội thoại 1"
    assert db.get(Conversation, gone) is None
    assert count(db, Message, Message.conversation_id == gone) == 0
    assert count(db, MessageMedia) == 1  # the other conversation's link only
    assert count(db, MediaItem, MediaItem.id.in_(files)) == 2
    assert count(db, Message, Message.conversation_id == other.id) == 1


def test_only_the_owner_may_delete(app: FastAPI, db: Session) -> None:
    owner, stranger = member(app), member(app)
    conversation = create_conversation(db, owner.id)

    with pytest.raises(ChatNotFoundError):
        delete_conversation(db, stranger.id, conversation.id)
    with pytest.raises(ChatNotFoundError):
        delete_conversation(db, owner.id, 99_999)
    assert db.get(Conversation, conversation.id) is not None


def test_the_title_is_free_again(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id, title="Đơn áo")

    delete_conversation(db, owner.id, conversation.id)

    assert create_conversation(db, owner.id, title="Đơn áo").title == "Đơn áo"


def test_delivery_news_for_a_deleted_message_is_not_found(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)
    message_id = send_message(db, owner.id, conversation.id, "chào", []).id

    delete_conversation(db, owner.id, conversation.id)

    with pytest.raises(ChatNotFoundError):
        set_delivery(db, message_id, "sent")


# ---------- HTTP ----------


def conversations(app: FastAPI, owner: User, n: int) -> list[int]:
    with app.state.sessionmaker() as db:
        return [create_conversation(db, owner.id).id for _ in range(n)]


def test_deleting_the_open_conversation_goes_to_chat_with_a_toast(
    app: FastAPI, client_as: OpenAs
) -> None:
    owner = member(app)
    client = client_as(owner)
    (only,) = conversations(app, owner, 1)

    response = client.post(f"/chat/{only}/delete", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/chat"
    page = client.get("/chat").text
    assert "Đã xóa hội thoại “Hội thoại 1”" in page
    assert "Chưa có hội thoại nào" in page
    assert client.get(f"/chat/{only}").status_code == 404


def test_deleting_from_the_list_stays_on_the_open_conversation(
    app: FastAPI, client_as: OpenAs
) -> None:
    owner = member(app)
    client = client_as(owner)
    first, second = conversations(app, owner, 2)

    response = client.post(
        f"/chat/{first}/delete", data={"current": str(second)}, follow_redirects=False
    )

    assert response.headers["location"] == f"/chat/{second}"


@pytest.mark.parametrize("current", ["self", "stranger", "missing"])
def test_a_current_that_is_gone_or_not_mine_goes_to_chat(
    app: FastAPI, db: Session, client_as: OpenAs, current: str
) -> None:
    owner, stranger = member(app), member(app)
    client = client_as(owner)
    (mine,) = conversations(app, owner, 1)
    (theirs,) = conversations(app, stranger, 1)
    value = {"self": mine, "stranger": theirs, "missing": 99_999}[current]

    response = client.post(
        f"/chat/{mine}/delete", data={"current": str(value)}, follow_redirects=False
    )

    assert response.headers["location"] == "/chat"


def test_a_deleted_conversation_is_not_found_to_its_open_tabs(
    app: FastAPI, client_as: OpenAs
) -> None:
    owner = member(app)
    client = client_as(owner)
    (gone,) = conversations(app, owner, 1)
    client.post(f"/chat/{gone}/delete")

    assert client.get(f"/chat/{gone}/messages?after=0").status_code == 404
    assert client.post(f"/chat/{gone}/messages", data={"body": "còn đó không"}).status_code == 404


def test_someone_elses_conversation_is_not_found_and_stays(
    app: FastAPI, db: Session, client_as: OpenAs
) -> None:
    owner, stranger = member(app), member(app)
    (theirs,) = conversations(app, stranger, 1)

    response = client_as(owner).post(f"/chat/{theirs}/delete", follow_redirects=False)

    assert response.status_code == 404
    assert db.get(Conversation, theirs) is not None


def test_deleting_needs_chat_use_and_the_csrf_token(
    app: FastAPI, db: Session, client_as: OpenAs, client_with: Callable[..., TestClient]
) -> None:
    owner = member(app)
    (mine,) = conversations(app, owner, 1)
    no_token = client_as(owner)
    del no_token.headers["X-CSRF-Token"]

    assert client_with("media.view").post(f"/chat/{mine}/delete").status_code == 403
    assert no_token.post(f"/chat/{mine}/delete", follow_redirects=False).status_code == 403
    assert db.get(Conversation, mine) is not None
