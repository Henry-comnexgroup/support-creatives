from datetime import timedelta

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.modules.chat import service
from app.modules.chat.naming import TitleError
from app.modules.chat.service import (
    ChatNotFoundError,
    DuplicateTitleError,
    create_conversation,
    list_conversations,
    owned_conversation,
    rename_conversation,
)
from tests.integration.chat.conftest import add_message, member


def test_the_system_names_conversations_in_order(app: FastAPI, db: Session) -> None:
    owner = member(app)

    titles = [create_conversation(db, owner.id).title for _ in range(3)]

    assert titles == ["Hội thoại 1", "Hội thoại 2", "Hội thoại 3"]


def test_a_number_the_user_took_is_skipped(app: FastAPI, db: Session) -> None:
    owner = member(app)
    first = create_conversation(db, owner.id)
    rename_conversation(db, owner.id, first.id, "Hội thoại 2")

    assert create_conversation(db, owner.id).title == "Hội thoại 3"
    third = create_conversation(db, owner.id)
    rename_conversation(db, owner.id, third.id, "Hội thoại 4")
    assert create_conversation(db, owner.id).title == "Hội thoại 5"


def test_two_people_may_both_have_hoi_thoai_1(app: FastAPI, db: Session) -> None:
    assert create_conversation(db, member(app).id).title == "Hội thoại 1"
    assert create_conversation(db, member(app).id).title == "Hội thoại 1"


def test_a_given_title_is_checked_like_a_rename(app: FastAPI, db: Session) -> None:
    owner = member(app)
    create_conversation(db, owner.id, " Hội thoại mẫu ")

    with pytest.raises(DuplicateTitleError):
        create_conversation(db, owner.id, "hội thoại MẪU")
    with pytest.raises(TitleError):
        create_conversation(db, owner.id, "  ")


def test_rename_refuses_a_title_another_of_my_conversations_has(app: FastAPI, db: Session) -> None:
    owner = member(app)
    first = create_conversation(db, owner.id)
    second = create_conversation(db, owner.id)
    rename_conversation(db, owner.id, first.id, "Đơn áo beige")

    with pytest.raises(DuplicateTitleError) as caught:
        rename_conversation(db, owner.id, second.id, " đơn ÁO BEIGE ")

    db.refresh(second)
    assert str(caught.value) == "Bạn đã có hội thoại tên này"
    assert second.title == "Hội thoại 2"


def test_renaming_to_its_own_title_or_another_case_is_fine(app: FastAPI, db: Session) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    rename_conversation(db, owner.id, conversation.id, "Hội thoại 1")
    renamed = rename_conversation(db, owner.id, conversation.id, "HỘI THOẠI 1")

    assert renamed.title == "HỘI THOẠI 1"


@pytest.mark.parametrize("title", ["", "   ", "x" * 101])
def test_rename_refuses_empty_or_long_titles(app: FastAPI, db: Session, title: str) -> None:
    owner = member(app)
    conversation = create_conversation(db, owner.id)

    with pytest.raises(TitleError):
        rename_conversation(db, owner.id, conversation.id, title)


def test_another_persons_conversation_is_not_found(app: FastAPI, db: Session) -> None:
    owner, stranger = member(app), member(app)
    conversation = create_conversation(db, owner.id)

    with pytest.raises(ChatNotFoundError):
        owned_conversation(db, stranger.id, conversation.id)
    with pytest.raises(ChatNotFoundError):
        rename_conversation(db, stranger.id, conversation.id, "Của tôi")
    with pytest.raises(ChatNotFoundError):
        owned_conversation(db, owner.id, 999_999)


def test_a_title_taken_by_a_request_running_alongside_moves_to_the_next_number(
    app: FastAPI, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = member(app)
    create_conversation(db, owner.id)
    real = service._taken_keys
    stale = iter([{"hội thoại 1"}])  # read before the other request committed "Hội thoại 2"

    def taken_keys(db: Session, owner_id: int) -> set[str]:
        return next(stale, None) or real(db, owner_id)

    create_conversation(db, owner.id)  # the request alongside: "Hội thoại 2"
    monkeypatch.setattr(service, "_taken_keys", taken_keys)

    assert create_conversation(db, owner.id).title == "Hội thoại 3"


def test_my_conversations_newest_activity_first(app: FastAPI, db: Session) -> None:
    owner = member(app)
    first = create_conversation(db, owner.id)
    second = create_conversation(db, owner.id)
    create_conversation(db, member(app).id)
    # D40 (N10): the message is surely newer than `second`. On Windows the clock moves in ~15.6 ms
    # steps, so made in the same step it had the same time, and the id tie-break put `second` first
    # (about one run in two failed, on origin/main too).
    message = add_message(db, first, created_at=second.created_at + timedelta(seconds=1))
    first.last_message_at = message.created_at
    db.commit()

    assert [c.id for c in list_conversations(db, owner.id)] == [first.id, second.id]
