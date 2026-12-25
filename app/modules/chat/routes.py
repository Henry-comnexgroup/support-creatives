"""/chat: the chat screen (SPEC-chat). Every route works on the caller's own conversations only."""

from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.chat import service
from app.modules.chat.models import Conversation
from app.modules.chat.naming import TitleError
from app.modules.chat.permissions import CHAT_USE
from app.modules.chat.timeline import list_time
from app.modules.identity import clock
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.media.permissions import MEDIA_UPLOAD
from app.web.render import render
from app.web.toast import redirect_with_toast

router = APIRouter(prefix="/chat", include_in_schema=False)
CanChat = Annotated[User, Depends(require(CHAT_USE))]
FormStr = Annotated[str, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]
CONVERSATIONS_CHANGED = "chatConversationsChanged"


def _owned(db: Session, user: User, conversation_id: int) -> Conversation:
    try:
        return service.owned_conversation(db, user.id, conversation_id)
    except service.ChatNotFoundError:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại") from None


def _sidebar_context(db: Session, user: User, current: Conversation | None) -> dict[str, Any]:
    now = clock.now()
    return {
        "conversations": [
            (c, list_time(c.last_message_at or c.created_at, now))
            for c in service.list_conversations(db, user.id)
        ],
        "conversation": current,
    }


def _page(request: Request, db: Session, user: User, conversation: Conversation | None) -> Response:
    items: list[service.TimelineItem] = []
    if conversation is not None:
        messages = service.recent_messages(db, user.id, conversation.id)
        before = service.previous_time(db, messages[0]) if messages else None
        items = service.timeline(db, messages, before)
    return render(
        request,
        "chat/chat.html",
        items=items,
        has_older=bool(items) and service.has_older(db, items[0].message),
        conversation_tools=service.conversation_tools(),
        **_sidebar_context(db, user, conversation),
    )


def _bare(db: Session, messages: list) -> list[service.TimelineItem]:
    """Messages re-rendered in place (status refresh, retry): no time mark above them."""
    return [replace(item, separator=None) for item in service.timeline(db, messages, None)]


@router.get("", response_class=HTMLResponse)
def chat_home(request: Request, db: DbSession, user: CanChat) -> Response:
    latest = service.latest_conversation(db, user.id)
    if latest is not None:
        return RedirectResponse(f"/chat/{latest.id}", status_code=303)
    return _page(request, db, user, None)


@router.post("")
def new_conversation(db: DbSession, user: CanChat) -> Response:
    conversation = service.create_conversation(db, user.id)
    return RedirectResponse(f"/chat/{conversation.id}", status_code=303)


@router.get("/_sidebar", response_class=HTMLResponse)
def sidebar(request: Request, db: DbSession, user: CanChat, current: int | None = None) -> Response:
    conversation = None
    if current is not None:
        try:
            conversation = service.owned_conversation(db, user.id, current)
        except service.ChatNotFoundError:
            conversation = None
    return render(request, "chat/_sidebar.html", **_sidebar_context(db, user, conversation))


@router.get("/{conversation_id}", response_class=HTMLResponse)
def conversation_page(
    request: Request, conversation_id: int, db: DbSession, user: CanChat
) -> Response:
    return _page(request, db, user, _owned(db, user, conversation_id))


@router.post("/{conversation_id}/title", response_class=HTMLResponse)
def rename(
    request: Request, conversation_id: int, db: DbSession, user: CanChat, title: FormStr = ""
) -> Response:
    conversation = _owned(db, user, conversation_id)
    try:
        service.rename_conversation(db, user.id, conversation_id, title)
    except (TitleError, service.DuplicateTitleError) as error:
        return render(
            request,
            "chat/_header.html",
            status_code=422,
            conversation=conversation,
            editing=True,
            typed=title,
            error=str(error),
        )
    response = render(request, "chat/_header.html", conversation=conversation)
    response.headers["HX-Trigger"] = CONVERSATIONS_CHANGED
    return response


@router.post("/{conversation_id}/delete")
def delete(
    request: Request,
    conversation_id: int,
    db: DbSession,
    user: CanChat,
    current: Annotated[int | None, Form()] = None,
) -> Response:
    """Delete one of my conversations (D28). From the list, `current` is the one left open."""
    try:
        title = service.delete_conversation(db, user.id, conversation_id)
    except service.ChatNotFoundError:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại") from None
    target = "/chat"
    if current is not None and current != conversation_id:
        try:
            target = f"/chat/{service.owned_conversation(db, user.id, current).id}"
        except service.ChatNotFoundError:
            target = "/chat"
    return redirect_with_toast(request, target, f"Đã xóa hội thoại “{title}”")


@router.post("/{conversation_id}/messages", response_class=HTMLResponse)
def send(
    request: Request,
    conversation_id: int,
    db: DbSession,
    user: CanChat,
    background: BackgroundTasks,
    body: FormStr = "",
    media_ids: Annotated[list[int] | None, Form()] = None,
) -> Response:
    _owned(db, user, conversation_id)
    if media_ids and MEDIA_UPLOAD not in getattr(request.state, "permissions", frozenset()):
        raise HTTPException(status_code=403, detail="Bạn không có quyền gửi ảnh, video.")
    try:
        message = service.send_message(db, user.id, conversation_id, body, media_ids or [])
    except service.MessageError as error:
        return JSONResponse({"error": str(error)}, status_code=422)
    if message.status == "sending":  # a send/receive module is attached: hand it over afterwards
        background.add_task(service.deliver, request.app.state.sessionmaker, message.id)
    items = service.timeline(db, [message], service.previous_time(db, message))
    response = render(request, "chat/_messages.html", status_code=201, items=items)
    response.headers["HX-Trigger"] = CONVERSATIONS_CHANGED
    return response


@router.get("/{conversation_id}/messages/state", response_class=HTMLResponse)
def message_states(
    request: Request, conversation_id: int, db: DbSession, user: CanChat, ids: str = ""
) -> Response:
    """C3: the caller's outgoing messages ?ids=1,2 as HTML, for the page to refresh their status."""
    _owned(db, user, conversation_id)
    wanted = [int(i) for i in ids.split(",") if i.strip().isdigit()]
    messages = service.outgoing_states(db, user.id, conversation_id, wanted)
    return render(request, "chat/_messages.html", items=_bare(db, messages))


@router.post("/{conversation_id}/messages/{message_id}/retry", response_class=HTMLResponse)
def retry(
    request: Request,
    conversation_id: int,
    message_id: int,
    db: DbSession,
    user: CanChat,
    background: BackgroundTasks,
) -> Response:
    """C4: "Gửi lại" on a failed message hands it to the retry handlers; returns it re-rendered."""
    _owned(db, user, conversation_id)
    try:
        message = service.retry_message(db, user.id, conversation_id, message_id)
    except service.ChatNotFoundError:
        raise HTTPException(status_code=404, detail="Không gửi lại được tin này") from None
    background.add_task(service.retry_delivery, request.app.state.sessionmaker, message.id)
    return render(request, "chat/_messages.html", items=_bare(db, [message]))


@router.get("/{conversation_id}/messages", response_class=HTMLResponse)
def message_page(
    request: Request,
    conversation_id: int,
    db: DbSession,
    user: CanChat,
    before: int | None = None,
    after: int | None = None,
) -> Response:
    """Older messages (?before=<id>, header X-Has-More) or newer ones (?after=<id>), as HTML."""
    _owned(db, user, conversation_id)
    if (before is None) == (after is None):
        raise HTTPException(status_code=422, detail="Cần đúng một trong hai: before hoặc after")
    more = False
    try:
        if before is not None:
            messages, more = service.messages_before(db, user.id, conversation_id, before)
        else:
            messages = service.messages_after(db, user.id, conversation_id, after or 0)
    except service.ChatNotFoundError:
        raise HTTPException(status_code=404, detail="Không tìm thấy tin nhắn") from None
    previous = service.previous_time(db, messages[0]) if messages else None
    response = render(
        request, "chat/_messages.html", items=service.timeline(db, messages, previous)
    )
    response.headers["X-Has-More"] = "1" if more else "0"
    return response


@router.get("/{conversation_id}/media")
def conversation_media(conversation_id: int, db: DbSession, user: CanChat) -> JSONResponse:
    """The viewer's list for this conversation (opened from a message's files)."""
    _owned(db, user, conversation_id)
    return JSONResponse(service.conversation_files(db, user.id, conversation_id))
