"""Chat rules. Every call takes the caller's user id and goes through `owned_conversation`:
a conversation is only ever seen by its owner (SPEC-chat, assumption 1).
"""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.chat.models import Conversation
from app.modules.chat.naming import normalize_title, system_title, title_key

CREATE_ATTEMPTS = 5


class ChatNotFoundError(LookupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy hội thoại")


class DuplicateTitleError(ValueError):
    def __init__(self) -> None:
        super().__init__("Bạn đã có hội thoại tên này")


def owned_conversation(db: Session, user_id: int, conversation_id: int) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.owner_id != user_id:
        raise ChatNotFoundError
    return conversation


def list_conversations(db: Session, owner_id: int) -> list[Conversation]:
    """The owner's conversations, the one with the latest message (or the newest) first."""
    activity = func.coalesce(Conversation.last_message_at, Conversation.created_at)
    stmt = (
        select(Conversation)
        .where(Conversation.owner_id == owner_id)
        .order_by(activity.desc(), Conversation.id.desc())
    )
    return list(db.scalars(stmt))


def latest_conversation(db: Session, owner_id: int) -> Conversation | None:
    conversations = list_conversations(db, owner_id)
    return conversations[0] if conversations else None


def _taken_keys(db: Session, owner_id: int) -> set[str]:
    return set(db.scalars(select(Conversation.title_key).where(Conversation.owner_id == owner_id)))


def create_conversation(db: Session, owner_id: int, title: str | None = None) -> Conversation:
    """A new conversation. Without a title the system names it "Hội thoại N"."""
    wanted = None if title is None else normalize_title(title)
    for _ in range(CREATE_ATTEMPTS):
        taken = _taken_keys(db, owner_id)
        name = wanted or system_title(len(taken), taken)
        if wanted is not None and title_key(name) in taken:
            raise DuplicateTitleError
        conversation = Conversation(owner_id=owner_id, title=name, title_key=title_key(name))
        db.add(conversation)
        try:
            db.commit()
        except IntegrityError:  # the same title committed by a request running alongside
            db.rollback()
            if wanted is not None:
                raise DuplicateTitleError from None
            continue
        return conversation
    raise RuntimeError("Không đặt được tên cho hội thoại mới, hãy thử lại.")


def rename_conversation(db: Session, user_id: int, conversation_id: int, raw: str) -> Conversation:
    conversation = owned_conversation(db, user_id, conversation_id)
    name = normalize_title(raw)
    key = title_key(name)
    if key != conversation.title_key and key in _taken_keys(db, user_id):
        raise DuplicateTitleError
    conversation.title, conversation.title_key = name, key
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise DuplicateTitleError from None
    return conversation
