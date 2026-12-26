"""Muse tools: pick a Gmail for a conversation, make a video from a prompt, send a failed one again.

Everything goes through muse-bridge and chat, so a video Claude asks for shows up in the user's own
/chat like any other. Errors are the sentences muse-bridge writes under the message.
"""

import threading
from typing import Any

from app.modules.chat import service as chat_service
from app.modules.chat.models import Message
from app.modules.chat.permissions import CHAT_USE
from app.modules.mcp import shapes
from app.modules.mcp.registry import McpToolError, ToolEnv, mcp_tool
from app.modules.media.permissions import MEDIA_UPLOAD
from app.modules.muse_bridge import service as bridge_service
from app.modules.muse_bridge.permissions import MUSE_USE

NOT_CONFIGURED = "Chưa cấu hình tool-muse (SC_TOOL_MUSE_TOKEN), nên chưa gửi được sang Muse."
NOT_FOUND = "Không tìm thấy hội thoại"
NO_RETRY = (
    "Không gửi lại được tin này: chỉ gửi lại được tin gửi bị lỗi, trong hội thoại của bạn đã chọn "
    "Gmail Muse."
)
TITLE_PREFIX = "Claude · "
TITLE_WORDS = 30


def _configured(env: ToolEnv) -> None:
    if not bridge_service.configured(env.app):
        raise McpToolError(NOT_CONFIGURED)


def _save(
    env: ToolEnv, conversation_id: int, gmail_id: int, ratio: str, kind: str | None = None
) -> Any:
    try:
        return bridge_service.save_settings(
            env.app, env.session, env.user.id, conversation_id, gmail_id, ratio, kind
        )
    except chat_service.ChatNotFoundError:
        raise McpToolError(NOT_FOUND) from None
    except bridge_service.SettingsError as error:
        raise McpToolError(str(error)) from None


def _settings(env: ToolEnv, row: Any) -> dict[str, Any]:
    choice, warning = bridge_service.picked(env.session, env.app.state.cipher, row)
    return {
        "conversation_id": row.conversation_id,
        "gmail": shapes.muse_gmail(choice) if choice is not None else None,
        "ratio": row.ratio,
        "kind": row.kind or "video",
        "warning": warning or None,
    }


def _hand_over(env: ToolEnv, deliver: Any, message_id: int) -> None:
    """Hand the message to the send modules in their own thread, as the chat routes do."""
    threading.Thread(target=deliver, args=(env.sessions, message_id), daemon=True).start()


@mcp_tool(MUSE_USE, read_only=True)
def list_muse_gmails(env: ToolEnv) -> dict[str, Any]:
    """Các Gmail dùng được để tạo video Muse, với trạng thái như bộ chọn trên /chat: "sẵn sàng",
    "chưa có cookie" (sẽ tự đăng nhập), "đang đăng nhập…", "hết lượt tuần tới 01/01 08:00"...

    Nên chọn Gmail "sẵn sàng" và không đang hết lượt (resting: false). unusable: các Gmail đang
    thuộc profile nhưng thiếu điều kiện, kèm lý do. configured: false nghĩa là app chưa nối
    tool-muse."""
    usable, unusable = bridge_service.options(env.session, env.app.state.cipher)
    return {
        "configured": bridge_service.configured(env.app),
        "gmails": [shapes.muse_gmail(choice) for choice in usable],
        "unusable": [{"gmail_id": item.gmail_id, "label": item.label} for item in unusable],
    }


@mcp_tool(MUSE_USE)
def set_conversation_muse(
    env: ToolEnv,
    conversation_id: int,
    gmail_id: int,
    ratio: str = "9:16",
    kind: str | None = None,
) -> dict[str, Any]:
    """Chọn Gmail Muse, khung (9:16, 16:9, 1:1) và loại (kind: "video" hoặc "image"; bỏ trống thì
    giữ loại đang chọn) cho một hội thoại của bạn, như bộ chọn ở đầu khung chat. Từ đó mọi tin gửi
    vào hội thoại này đi Muse và ra video hoặc ảnh theo loại. Gmail chưa có cookie sống thì app bắt
    đầu đăng nhập ở nền."""
    _configured(env)
    return _settings(env, _save(env, conversation_id, gmail_id, ratio, kind))


def _title(prompt: str) -> str:
    words = " ".join(prompt.split())
    return TITLE_PREFIX + (words[:TITLE_WORDS] or "video")


@mcp_tool(MUSE_USE, open_world=True)
def generate_video(
    env: ToolEnv,
    prompt: str,
    gmail_id: int,
    image_media_ids: list[int] | None = None,
    ratio: str = "9:16",
    conversation_id: int | None = None,
) -> dict[str, Any]:
    """Tạo một video Muse 10 giây từ prompt và 0 tới 9 ảnh tham chiếu của kho (image_media_ids, theo
    thứ tự Image 1, 2, 3…), bằng Gmail đã chọn (xem list_muse_gmails). Dùng lượt thật của Gmail.

    Không truyền conversation_id thì tạo hội thoại mới "Claude · <đầu prompt>". Trả
    conversation_id và message_id; chờ video bằng wait_for_messages(conversation_id,
    after_id=message_id): video về là một tin nhận có media_ids."""
    env.require(CHAT_USE)
    if image_media_ids:
        env.require(MEDIA_UPLOAD)
    _configured(env)
    db = env.session
    if conversation_id is None:
        try:
            conversation = chat_service.create_conversation(db, env.user.id, _title(prompt))
        except chat_service.DuplicateTitleError:
            conversation = chat_service.create_conversation(db, env.user.id)
        conversation_id = conversation.id
    row = _save(env, conversation_id, gmail_id, ratio, kind="video")  # a video, whatever was picked
    try:
        message = chat_service.send_message(
            db, env.user.id, conversation_id, prompt, image_media_ids or []
        )
    except chat_service.MessageError as error:
        raise McpToolError(str(error)) from None
    _hand_over(env, chat_service.deliver, message.id)
    return _settings(env, row) | {"message_id": message.id, "status": message.status}


@mcp_tool(MUSE_USE, open_world=True)
def retry_message(env: ToolEnv, message_id: int) -> dict[str, Any]:
    """Gửi lại một tin bị lỗi, như nút "Gửi lại" dưới tin: cùng chữ và ảnh, bằng Gmail và khung
    đang chọn của hội thoại (đổi Gmail trước bằng set_conversation_muse nếu Gmail cũ hết lượt)."""
    env.require(CHAT_USE)
    db = env.session
    found = db.get(Message, message_id)
    if found is None:
        raise McpToolError(NO_RETRY)
    try:
        message = chat_service.retry_message(db, env.user.id, found.conversation_id, message_id)
    except chat_service.ChatNotFoundError:
        raise McpToolError(NO_RETRY) from None
    _hand_over(env, chat_service.retry_delivery, message.id)
    return shapes.message(message)
