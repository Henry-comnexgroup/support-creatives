"""Chat rules. Every call takes the caller's user id and goes through `owned_conversation`:
a conversation is only ever seen by its owner (SPEC-chat, assumption 1).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.chat.models import MAX_FILES, Conversation, Message, MessageMedia
from app.modules.chat.naming import normalize_title, system_title, title_key
from app.modules.chat.timeline import preview, separator_label
from app.modules.identity import clock
from app.modules.media import service as media_service
from app.modules.media.models import MediaItem
from app.modules.media.service import format_count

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


MAX_BODY = 20_000
PAGE_SIZE = 50


class MessageError(ValueError):
    """A message that cannot be sent as it is (422)."""


@dataclass(frozen=True, slots=True)
class TimelineItem:
    """A message as the screen shows it: the time mark above it (if any) and its files."""

    message: Message
    separator: str | None
    files: list[dict[str, Any]]


def _clean_body(body: str) -> str:
    return (body or "").replace("\r\n", "\n").replace("\r", "\n").strip()


def _files(db: Session, media_ids: Sequence[int]) -> list[MediaItem]:
    """The files to attach, in the order given, each once; at most MAX_FILES, all in the store."""
    wanted = list(dict.fromkeys(media_ids))
    if len(wanted) > MAX_FILES:
        raise MessageError(f"Mỗi tin tối đa {MAX_FILES} tệp.")
    found = media_service.get_items(db, wanted)
    if len(found) != len(wanted):
        raise MessageError("Có tệp không còn trong kho media.")
    return [found[media_id] for media_id in wanted]


def send_message(
    db: Session, user_id: int, conversation_id: int, body: str, media_ids: Sequence[int] = ()
) -> Message:
    """Save the caller's message in their conversation (status "saved": nothing is sent out yet)."""
    conversation = owned_conversation(db, user_id, conversation_id)
    text = _clean_body(body)
    files = _files(db, media_ids)
    if not text and not files:
        raise MessageError("Tin nhắn trống: hãy gõ chữ hoặc đính kèm ảnh, video.")
    if len(text) > MAX_BODY:
        raise MessageError(f"Tin nhắn tối đa {format_count(MAX_BODY)} ký tự.")
    now = clock.now()
    message = Message(
        conversation_id=conversation.id,
        direction="out",
        body=text,
        status="saved",
        sender_user_id=user_id,
        created_at=now,
        media_links=[
            MessageMedia(position=position, media_id=item.id) for position, item in enumerate(files)
        ],
    )
    db.add(message)
    conversation.last_message_at = now
    conversation.last_preview = preview(text, [item.kind for item in files])
    db.commit()
    return message


def recent_messages(db: Session, user_id: int, conversation_id: int) -> list[Message]:
    """The newest `PAGE_SIZE` messages, oldest first (how the screen opens)."""
    owned_conversation(db, user_id, conversation_id)
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(PAGE_SIZE)
    )
    return list(reversed(db.scalars(stmt).all()))


def previous_time(db: Session, message: Message) -> datetime | None:
    """When the message just before this one was written, for its time mark."""
    stmt = (
        select(Message.created_at)
        .where(
            Message.conversation_id == message.conversation_id,
            or_(
                Message.created_at < message.created_at,
                and_(Message.created_at == message.created_at, Message.id < message.id),
            ),
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(1)
    )
    return db.scalar(stmt)


def timeline(db: Session, messages: list[Message], before: datetime | None) -> list[TimelineItem]:
    """Messages in order, each with its time mark; `before` is the message above the first one."""
    now = clock.now()
    ids = [link.media_id for message in messages for link in message.media_links]
    items = media_service.get_items(db, ids)
    result = []
    previous = before
    for message in messages:
        files = [
            media_service.viewer_entry(items[link.media_id])
            | {"key": f"{message.id}-{link.position}"}
            for link in message.media_links
            if link.media_id in items
        ]
        result.append(
            TimelineItem(message, separator_label(previous, message.created_at, now), files)
        )
        previous = message.created_at
    return result


MAX_NEW = 200


def _anchor(db: Session, conversation_id: int, message_id: int) -> Message:
    message = db.get(Message, message_id)
    if message is None or message.conversation_id != conversation_id:
        raise ChatNotFoundError
    return message


def messages_before(
    db: Session, user_id: int, conversation_id: int, before_id: int
) -> tuple[list[Message], bool]:
    """The page of messages just older than `before_id`, oldest first, and whether more remain."""
    owned_conversation(db, user_id, conversation_id)
    anchor = _anchor(db, conversation_id, before_id)
    stmt = (
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            or_(
                Message.created_at < anchor.created_at,
                and_(Message.created_at == anchor.created_at, Message.id < anchor.id),
            ),
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(PAGE_SIZE + 1)
    )
    found = list(db.scalars(stmt))
    return list(reversed(found[:PAGE_SIZE])), len(found) > PAGE_SIZE


def messages_after(db: Session, user_id: int, conversation_id: int, after_id: int) -> list[Message]:
    """Messages written since `after_id` was shown (by id, so a late incoming one is not missed)."""
    owned_conversation(db, user_id, conversation_id)
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id, Message.id > after_id)
        .order_by(Message.created_at, Message.id)
        .limit(MAX_NEW)
    )
    return list(db.scalars(stmt))


def has_older(db: Session, message: Message) -> bool:
    return previous_time(db, message) is not None


def conversation_files(db: Session, user_id: int, conversation_id: int) -> list[dict[str, Any]]:
    """Every file in the conversation, both sides, in message order: what the viewer walks."""
    owned_conversation(db, user_id, conversation_id)
    rows = db.execute(
        select(MessageMedia.message_id, MessageMedia.position, MessageMedia.media_id)
        .join(Message, Message.id == MessageMedia.message_id)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at, Message.id, MessageMedia.position)
    ).all()
    items = media_service.get_items(db, [row.media_id for row in rows])
    return [
        media_service.viewer_entry(items[row.media_id])
        | {"key": f"{row.message_id}-{row.position}"}
        for row in rows
        if row.media_id in items
    ]
