import pytest
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.chat.models import Message, MessageMedia
from app.modules.identity.models import Permission, Role
from app.modules.identity.service_roles import effective_permissions
from tests.conftest import MakeUser
from tests.integration.chat.conftest import add_conversation, add_message, member
from tests.integration.media.conftest import add_item


def test_defaults(app: FastAPI, db: Session) -> None:
    conversation = add_conversation(db, member(app))
    message = add_message(db, conversation)

    assert conversation.last_message_at is None and conversation.last_preview == ""
    assert conversation.created_at is not None and conversation.updated_at is not None
    assert message.error is None and message.external_id is None and message.sender_user_id is None
    assert message.created_at is not None


def test_a_title_is_unique_within_one_owner_only(app: FastAPI, db: Session) -> None:
    owner, other = member(app), member(app)
    add_conversation(db, owner, "Đơn áo")
    add_conversation(db, other, "Đơn áo")

    with pytest.raises(IntegrityError):
        add_conversation(db, owner, "ĐƠN ÁO")


def test_an_external_id_is_unique_within_a_conversation(app: FastAPI, db: Session) -> None:
    owner = member(app)
    first, second = add_conversation(db, owner, "A"), add_conversation(db, owner, "B")
    add_message(db, first, external_id="x1")
    add_message(db, second, external_id="x1")
    add_message(db, first)
    add_message(db, first)

    with pytest.raises(IntegrityError):
        add_message(db, first, external_id="x1")


@pytest.mark.parametrize(
    "values",
    [{"direction": "sideways"}, {"status": "lost"}, {"direction": "in", "status": "saved"}],
)
def test_direction_and_status_stay_in_their_lists(
    app: FastAPI, db: Session, values: dict[str, object]
) -> None:
    conversation = add_conversation(db, member(app))

    with pytest.raises(IntegrityError):
        add_message(db, conversation, **values)


def test_a_message_holds_up_to_ten_files_in_order_and_files_cannot_vanish(
    app: FastAPI, db: Session
) -> None:
    message = add_message(db, add_conversation(db, member(app)))
    items = [add_item(db, f"anh-{n}.jpg") for n in range(3)]
    for position, item in enumerate(items):
        db.add(MessageMedia(message_id=message.id, media_id=item.id, position=position))
    db.commit()
    db.refresh(message)

    assert [link.media_id for link in message.media_links] == [item.id for item in items]
    with pytest.raises(IntegrityError):
        db.add(MessageMedia(message_id=message.id, media_id=items[0].id, position=10))
        db.commit()
    db.rollback()
    with pytest.raises(IntegrityError):
        db.execute(text("DELETE FROM media_items WHERE id = :id"), {"id": items[0].id})
        db.commit()


def test_deleting_a_conversation_deletes_its_messages_and_links(app: FastAPI, db: Session) -> None:
    conversation = add_conversation(db, member(app))
    message = add_message(db, conversation)
    db.add(MessageMedia(message_id=message.id, media_id=add_item(db).id, position=0))
    db.commit()

    db.execute(text("DELETE FROM chat_conversations WHERE id = :id"), {"id": conversation.id})
    db.commit()

    assert db.scalars(select(Message)).all() == []
    assert db.scalars(select(MessageMedia)).all() == []


def test_members_may_use_chat_by_default(db: Session, make_user: MakeUser) -> None:
    role = db.scalars(select(Role).where(Role.key == "member")).one()
    ordinary = make_user(roles=("member",))

    assert db.get(Permission, "chat.use") is not None
    assert "chat.use" in {p.key for p in role.permissions}
    assert "chat.use" in set(effective_permissions(ordinary))
