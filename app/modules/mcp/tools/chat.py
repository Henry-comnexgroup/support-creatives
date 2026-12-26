"""Chat tools: the caller's own conversations, sending as on /chat, waiting for what comes back."""

import threading
import time
from typing import Any

import anyio
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.chat import service as chat_service
from app.modules.chat.models import Message
from app.modules.chat.naming import TitleError
from app.modules.chat.permissions import CHAT_USE
from app.modules.mcp import shapes
from app.modules.mcp.registry import McpToolError, ToolEnv, mcp_tool
from app.modules.media.permissions import MEDIA_UPLOAD

PAGE = 50
POLL_SECONDS = 2.0
# Claude Code drops a tool call after about 60 s (measured on the bench, 2026-12-26): stay under it
# and let Claude call again.
DEFAULT_WAIT_SECONDS = 45
MAX_WAIT_SECONDS = 50
NOT_FOUND = "Không tìm thấy hội thoại"


def _owned(db: Session, env: ToolEnv, conversation_id: int) -> Any:
    try:
        return chat_service.owned_conversation(db, env.user.id, conversation_id)
    except chat_service.ChatNotFoundError:
        raise McpToolError(NOT_FOUND) from None


@mcp_tool(CHAT_USE, read_only=True)
def list_conversations(env: ToolEnv, page: int = 1) -> dict[str, Any]:
    """Các hội thoại chat của bạn (chỉ của bạn), hội thoại có tin mới nhất trước, 50 một trang."""
    rows = chat_service.list_conversations(env.session, env.user.id)
    start = (max(1, page) - 1) * PAGE
    return {
        "conversations": [shapes.conversation(row) for row in rows[start : start + PAGE]],
        "page": max(1, page),
        "has_more": len(rows) > start + PAGE,
    }


@mcp_tool(CHAT_USE)
def create_conversation(env: ToolEnv, title: str | None = None) -> dict[str, Any]:
    """Tạo một hội thoại chat mới của bạn, như nút tạo trên /chat. Không đặt tên thì hệ thống đặt
    "Hội thoại N"; tên không được trùng hội thoại khác của bạn."""
    try:
        row = chat_service.create_conversation(env.session, env.user.id, title)
    except (chat_service.DuplicateTitleError, TitleError) as error:
        raise McpToolError(str(error)) from None
    return shapes.conversation(row)


@mcp_tool(CHAT_USE, read_only=True)
def get_messages(env: ToolEnv, conversation_id: int, after_id: int = 0) -> dict[str, Any]:
    """Tin của một hội thoại, cũ trước mới sau: 50 tin mới nhất, hoặc các tin sau after_id.

    Mỗi tin có chiều (out: bạn gửi, in: nhận về), chữ, media_ids (xem bằng get_media), và với tin
    gửi: trạng thái (saved: chỉ lưu; sending: đang gửi; sent: đã gửi; failed: lỗi), lỗi, ghi chú."""
    db = env.session
    conversation = _owned(db, env, conversation_id)
    if after_id > 0:
        rows = chat_service.messages_after(db, env.user.id, conversation_id, after_id)
    else:
        rows = chat_service.recent_messages(db, env.user.id, conversation_id)
    messages = [shapes.message(row) for row in rows]
    return {
        "conversation": shapes.conversation(conversation),
        "messages": messages,
        "last_id": max((m["id"] for m in messages), default=after_id),
    }


@mcp_tool(CHAT_USE)
def send_message(
    env: ToolEnv, conversation_id: int, text: str, media_ids: list[int] | None = None
) -> dict[str, Any]:
    """Gửi một tin vào hội thoại của bạn, như bấm Gửi trên /chat: chữ kèm tối đa 10 ảnh, video
    của kho (media_ids). Hội thoại đã chọn Gmail Muse thì tin đi Muse để tạo video; chờ kết quả
    bằng wait_for_messages với after_id là id của tin này."""
    if media_ids:
        env.require(MEDIA_UPLOAD)
    db = env.session
    _owned(db, env, conversation_id)
    try:
        message = chat_service.send_message(db, env.user.id, conversation_id, text, media_ids or [])
    except chat_service.MessageError as error:
        raise McpToolError(str(error)) from None
    shaped = shapes.message(message)
    sessions = env.sessions
    threading.Thread(target=chat_service.deliver, args=(sessions, message.id), daemon=True).start()
    return shaped


def _pending(db: Session, conversation_id: int, upto_id: int) -> list[Message]:
    stmt = (
        select(Message)
        .where(
            Message.conversation_id == conversation_id,
            Message.direction == "out",
            Message.status == "sending",
            Message.id <= upto_id,
        )
        .order_by(Message.id)
    )
    return list(db.scalars(stmt))


@mcp_tool(CHAT_USE, read_only=True)
async def wait_for_messages(
    env: ToolEnv, conversation_id: int, after_id: int, timeout_sec: int = DEFAULT_WAIT_SECONDS
) -> dict[str, Any]:
    """Chờ tới khi hội thoại có tin mới sau after_id (ví dụ video Muse về) hoặc một tin đang gửi
    đổi trạng thái (sent, failed), tối đa timeout_sec giây (tối đa 50). Nếu after_id là tin bạn
    gửi và tin đó đã xong (sent, failed, saved) thì trả ngay.

    Trả messages (tin mới), updated (tin gửi vừa có kết quả), pending (tin còn đang gửi, kèm
    ghi chú tiến độ) và timed_out. Hết giờ mà chưa có gì thì gọi lại với cùng after_id."""
    timeout = min(max(timeout_sec, 0), MAX_WAIT_SECONDS)
    deadline = time.monotonic() + timeout

    def look(watched: list[int]) -> tuple[list[dict[str, Any]], ...]:
        """New messages, watched messages that finished, messages still sending. The watched ones
        are read before the pending ones, so a message that finishes in between is never in both."""
        with env.sessions() as db:
            _owned(db, env, conversation_id)
            rows = db.scalars(
                select(Message)
                .where(Message.id.in_(watched), Message.conversation_id == conversation_id)
                .order_by(Message.id)
            )
            done = [
                shapes.message(m) for m in rows if m.direction == "out" and m.status != "sending"
            ]
            new = chat_service.messages_after(db, env.user.id, conversation_id, after_id)
            pending = _pending(db, conversation_id, after_id)
            finished = {m["id"] for m in done}
            return (
                [shapes.message(m) for m in new],
                done,
                [shapes.message(m) for m in pending if m.id not in finished],
            )

    # The message Claude waits on may have finished before this call: then say so at once.
    new, updated, pending = await anyio.to_thread.run_sync(look, [after_id])
    watched = [after_id, *(m["id"] for m in pending)]
    while True:
        timed_out = time.monotonic() >= deadline
        if new or updated or timed_out:
            return {
                "messages": new,
                "updated": updated,
                "pending": pending,
                "timed_out": timed_out and not (new or updated),
                "last_id": max((m["id"] for m in new), default=after_id),
            }
        await anyio.sleep(POLL_SECONDS)
        new, updated, pending = await anyio.to_thread.run_sync(look, watched)
