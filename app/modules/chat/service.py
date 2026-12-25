"""Chat rules. Every call takes the caller's user id and goes through `owned_conversation`:
a conversation is only ever seen by its owner (SPEC-chat, assumption 1).
"""

import logging
from collections.abc import Callable, Sequence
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
logger = logging.getLogger(__name__)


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


def delete_conversation(db: Session, user_id: int, conversation_id: int) -> str:
    """Delete the caller's conversation with its messages (D28); the files stay in the media store.

    Returns the title it had, for the toast.
    """
    conversation = owned_conversation(db, user_id, conversation_id)
    title = conversation.title
    db.delete(conversation)  # chat_messages and chat_message_media go by ON DELETE CASCADE
    db.commit()
    db.expire_all()  # messages loaded before are gone from the database
    return title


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
    retryable: bool = False  # a failed outgoing message a module can send again ("Gửi lại", C4)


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
        status="sending" if handles(db, conversation.id) else "saved",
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
    retry = bool(messages) and bool(_applying_retry(db, messages[0].conversation_id))
    result = []
    previous = before
    for message in messages:
        files = [
            media_service.viewer_entry(items[link.media_id])
            | {"key": f"{message.id}-{link.position}"}
            for link in message.media_links
            if link.media_id in items
        ]
        retryable = retry and message.direction == "out" and message.status == "failed"
        result.append(
            TimelineItem(
                message, separator_label(previous, message.created_at, now), files, retryable
            )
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


# ---------- contract for the send/receive module (attached later, SPEC-chat "Hợp đồng") ----------

DELIVERY_STATUSES = ("sending", "sent", "failed")
MAX_ERROR = 500
MAX_NOTE = 200


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    """A message to send out. Read the files with media.service.open_original."""

    id: int
    conversation_id: int
    owner_id: int
    body: str
    media: list[MediaItem]


OutgoingHandler = Callable[[OutgoingMessage], None]
Applies = Callable[[Session, int], bool]  # (db, conversation_id) -> does the handler take it?
_handlers: list[tuple[OutgoingHandler, Applies | None]] = []


def register_outgoing_handler(
    handler: OutgoingHandler, applies: Applies | None = None
) -> Callable[[], None]:
    """Call `handler` for messages saved from now on; returns a function that undoes it.

    `applies(db, conversation_id)` limits it to some conversations (muse-bridge C1: only the ones a
    Gmail was picked for). Without it the handler takes every conversation, as before.
    """
    entry = (handler, applies)
    _handlers.append(entry)

    def unregister() -> None:
        if entry in _handlers:
            _handlers.remove(entry)

    return unregister


def outgoing_handlers() -> tuple[OutgoingHandler, ...]:
    return tuple(handler for handler, _applies in _handlers)


def _applying(db: Session, conversation_id: int) -> list[OutgoingHandler]:
    return [h for h, applies in _handlers if applies is None or applies(db, conversation_id)]


def handles(db: Session, conversation_id: int) -> bool:
    """True when a send/receive module takes this conversation's outgoing messages."""
    return bool(_applying(db, conversation_id))


# ---------- "Gửi lại" (C4) ----------

_retry_handlers: list[tuple[OutgoingHandler, Applies | None]] = []


def register_retry_handler(
    handler: OutgoingHandler, applies: Applies | None = None
) -> Callable[[], None]:
    """Call `handler` when the owner presses "Gửi lại" on a failed message (C4)."""
    entry = (handler, applies)
    _retry_handlers.append(entry)

    def unregister() -> None:
        if entry in _retry_handlers:
            _retry_handlers.remove(entry)

    return unregister


def _applying_retry(db: Session, conversation_id: int) -> list[OutgoingHandler]:
    return [h for h, applies in _retry_handlers if applies is None or applies(db, conversation_id)]


def retry_message(db: Session, user_id: int, conversation_id: int, message_id: int) -> Message:
    """Put the owner's failed message back to "sending" for a retry handler (the route calls
    retry_delivery afterwards). Not theirs, not failed, or nobody to send it: ChatNotFoundError."""
    owned_conversation(db, user_id, conversation_id)
    message = db.get(Message, message_id)
    if (
        message is None
        or message.conversation_id != conversation_id
        or message.direction != "out"
        or message.status != "failed"
        or not _applying_retry(db, conversation_id)
    ):
        raise ChatNotFoundError
    message.status, message.error, message.delivery_note = "sending", None, None
    db.commit()
    return message


def _outgoing(db: Session, message: Message, conversation: Conversation) -> OutgoingMessage:
    items = media_service.get_items(db, [link.media_id for link in message.media_links])
    return OutgoingMessage(
        id=message.id,
        conversation_id=conversation.id,
        owner_id=conversation.owner_id,
        body=message.body,
        media=[items[link.media_id] for link in message.media_links if link.media_id in items],
    )


def retry_delivery(sessionmaker: Callable[[], Session], message_id: int) -> None:
    """Hand a message put back by retry_message to the retry handlers (its own session)."""
    with sessionmaker() as db:
        message = db.get(Message, message_id)
        conversation = db.get(Conversation, message.conversation_id) if message else None
        if message is None or conversation is None:
            return
        outgoing = _outgoing(db, message, conversation)
        for handler in _applying_retry(db, conversation.id):
            try:
                handler(outgoing)
            except Exception as exc:
                logger.exception("Gửi lại tin %s bị lỗi", message_id)
                set_delivery(db, message_id, "failed", error=str(exc) or type(exc).__name__)
                return


def outgoing_states(
    db: Session, user_id: int, conversation_id: int, message_ids: Sequence[int]
) -> list[Message]:
    """The caller's outgoing messages among `message_ids` (C3: the page asks how they are doing)."""
    owned_conversation(db, user_id, conversation_id)
    wanted = list(dict.fromkeys(message_ids))[:MAX_NEW]
    if not wanted:
        return []
    stmt = select(Message).where(
        Message.conversation_id == conversation_id,
        Message.direction == "out",
        Message.id.in_(wanted),
    )
    return list(db.scalars(stmt.order_by(Message.created_at, Message.id)))


# ---------- tools in the conversation header (C5) ----------

_conversation_tools: list[str] = []


def register_conversation_tool(template: str) -> Callable[[], None]:
    """Show `template` in the conversation header (muse-bridge: the Gmail picker). It gets
    `conversation`; it loads anything else itself (for example hx-get on load)."""
    if template not in _conversation_tools:
        _conversation_tools.append(template)
    return lambda: _conversation_tools.remove(template) if template in _conversation_tools else None


def conversation_tools() -> list[str]:
    return list(_conversation_tools)


def deliver(sessionmaker: Callable[[], Session], message_id: int) -> None:
    """Hand a saved message to every handler, after the request (its own session).

    A handler that raises marks the message failed with the reason; the message itself stays.
    """
    with sessionmaker() as db:
        message = db.get(Message, message_id)
        if message is None:
            return
        conversation = db.get(Conversation, message.conversation_id)
        if conversation is None:
            return
        outgoing = _outgoing(db, message, conversation)
        for handler in _applying(db, conversation.id):
            try:
                handler(outgoing)
            except Exception as exc:
                logger.exception("Gửi tin %s ra ngoài bị lỗi", message_id)
                set_delivery(db, message_id, "failed", error=str(exc) or type(exc).__name__)
                return


def set_delivery(
    db: Session,
    message_id: int,
    status: str,
    error: str | None = None,
    external_id: str | None = None,
    note: str | None = None,
) -> Message:
    """Record how sending an outgoing message went (for the send/receive module).

    `note` is the short line shown under a message still "sending" (C2, at most 200 characters);
    any other status clears it.
    """
    if status not in DELIVERY_STATUSES:
        raise ValueError(f"Trạng thái gửi không hợp lệ: {status}")
    message = db.get(Message, message_id)
    if message is None:
        raise ChatNotFoundError
    if message.direction != "out":
        raise ValueError("Chỉ đặt trạng thái gửi cho tin gửi đi.")
    message.status = status
    message.error = ((error or "")[:MAX_ERROR] or None) if status == "failed" else None
    message.delivery_note = ((note or "")[:MAX_NOTE] or None) if status == "sending" else None
    if external_id is not None:
        message.external_id = external_id
    db.commit()
    return message


def add_incoming(
    db: Session,
    conversation_id: int,
    body: str = "",
    media_ids: Sequence[int] = (),
    external_id: str | None = None,
    created_at: datetime | None = None,
) -> Message | None:
    """Add a message received from the other side; None when `external_id` was already added.

    Files received are put in the media store first (media.service.store_file, source "incoming").
    """
    conversation = db.get(Conversation, conversation_id)
    if conversation is None:
        raise ChatNotFoundError
    if external_id is not None and db.scalar(
        select(Message.id).where(
            Message.conversation_id == conversation_id, Message.external_id == external_id
        )
    ):
        return None
    text = _clean_body(body)
    files = _files(db, media_ids)
    if not text and not files:
        raise MessageError("Tin nhận được trống.")
    when = created_at or clock.now()
    message = Message(
        conversation_id=conversation_id,
        direction="in",
        body=text,
        external_id=external_id,
        created_at=when,
        media_links=[
            MessageMedia(position=position, media_id=item.id) for position, item in enumerate(files)
        ],
    )
    db.add(message)
    latest = conversation.last_message_at
    conversation.last_message_at = when if latest is None or when > latest else latest
    conversation.last_preview = preview(text, [item.kind for item in files])
    try:
        db.commit()
    except IntegrityError:  # the same external_id added by a call running alongside
        db.rollback()
        return None
    return message
