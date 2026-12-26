"""Media store tools: search, types, one file (with a picture), upload and download links."""

import base64
import json
from typing import Any

from mcp.types import CallToolResult, ImageContent, TextContent

from app.modules.identity import clock
from app.modules.mcp import shapes, tickets
from app.modules.mcp.registry import McpToolError, ToolEnv, mcp_tool
from app.modules.media import service as media_service
from app.modules.media.permissions import MEDIA_UPLOAD, MEDIA_VIEW

NOT_FOUND = "Không tìm thấy tệp trong kho."
PICTURE_MIME = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}
MAX_PICTURE_BYTES = 1024 * 1024


@mcp_tool(MEDIA_VIEW, read_only=True)
def search_media(
    env: ToolEnv,
    query: str = "",
    kind: str = "",
    source: str = "",
    type_id: int | None = None,
    page: int = 1,
) -> dict[str, Any]:
    """Tìm tệp trong kho media (dùng chung), mới nhất trước, 60 tệp một trang.

    query: tìm theo tên tệp. kind: "image" hoặc "video". source: "upload" (tải lên), "paste"
    (dán), "incoming" (nhận về, ví dụ video Muse), "demo". type_id: loại tệp (xem
    list_media_types). Trả id, tên, ảnh hay video, kích thước, loại tệp; has_more cho biết còn trang
    sau."""
    filters = media_service.MediaFilter.parse(
        kind=kind, q=query, type="" if type_id is None else str(type_id), source=source
    )
    found = media_service.list_media(env.session, filters, max(1, page))
    return {
        "items": [shapes.media(item) for item in found.items],
        "page": found.number,
        "pages": found.pages,
        "total": found.total,
        "has_more": found.number < found.pages,
    }


@mcp_tool(MEDIA_VIEW, read_only=True)
def list_media_types(env: ToolEnv) -> dict[str, Any]:
    """Các loại tệp người dùng gắn trong kho media (ví dụ "Cảnh", "Mẫu"), kèm số tệp mỗi loại."""
    types = media_service.list_types(env.session)
    return {"types": [shapes.media_type(kind, files) for kind, files in types]}


@mcp_tool(MEDIA_VIEW, read_only=True)
def get_media(env: ToolEnv, media_id: int) -> CallToolResult:
    """Thông tin một tệp trong kho, kèm hình để bạn xem: ảnh đại diện nếu đã có, hoặc chính ảnh
    gốc nếu nhỏ hơn 1 MB. Video chưa có ảnh đại diện thì không có hình."""
    item = media_service.get_item(env.session, media_id)
    if item is None:
        raise McpToolError(NOT_FOUND)
    shaped = shapes.media(item)
    content: list[TextContent | ImageContent] = [
        TextContent(type="text", text=json.dumps(shaped, ensure_ascii=False))
    ]
    picture = _picture(env, item)
    if picture is not None:
        data, mime = picture
        encoded = base64.b64encode(data).decode()
        content.append(ImageContent(type="image", data=encoded, mime_type=mime))
    return CallToolResult(content=content, structured_content=shaped)


def _picture(env: ToolEnv, item: Any) -> tuple[bytes, str] | None:
    settings = env.app.state.settings
    thumb = media_service.thumb_file(settings, item)
    if thumb is not None:
        return thumb.read_bytes(), PICTURE_MIME[item.thumb_format]
    if item.kind != "image" or item.format not in PICTURE_MIME:
        return None
    original = media_service.original_file(settings, item)
    if original is None or original.stat().st_size > MAX_PICTURE_BYTES:
        return None
    return original.read_bytes(), PICTURE_MIME[item.format]


@mcp_tool(MEDIA_UPLOAD)
def create_upload_link(env: ToolEnv, type_id: int | None = None) -> dict[str, Any]:
    """Tạo link để tải tệp trên máy người dùng lên kho media: dùng 10 phút, tối đa 10 tệp.

    Chạy lệnh curl trả về cho từng tệp (thay <đường dẫn tệp>); mỗi lần app trả JSON có media_id.
    Tệp trùng nội dung với tệp đã có thì trả tệp đó (duplicate: true). type_id: gắn loại cho tệp
    mới (cần quyền quản lý kho)."""
    secret = env.app.state.settings.secret_key
    raw = tickets.issue_upload(secret, user_id=env.user.id, now=clock.now())
    url = f"{env.base_url}/mcp/upload/{raw}"
    if type_id is not None:
        url += f"?type_id={type_id}"
    return {
        "url": url,
        "expires_at": shapes.local_iso(clock.now() + tickets.UPLOAD_LIFETIME),
        "max_files": tickets.UPLOAD_MAX_FILES,
        "curl": f'curl -sS -F "file=@<đường dẫn tệp>" "{url}"',
    }


@mcp_tool(MEDIA_VIEW, read_only=True)
def get_download_link(env: ToolEnv, media_id: int) -> dict[str, Any]:
    """Tạo link tải một tệp của kho về máy người dùng (dùng 15 phút), kèm lệnh curl mẫu."""
    item = media_service.get_item(env.session, media_id)
    if item is None:
        raise McpToolError(NOT_FOUND)
    raw = tickets.issue_download(
        env.app.state.settings.secret_key, user_id=env.user.id, media_id=item.id, now=clock.now()
    )
    url = f"{env.base_url}/mcp/download/{raw}"
    return {
        "url": url,
        "name": item.name,
        "expires_at": shapes.local_iso(clock.now() + tickets.DOWNLOAD_LIFETIME),
        "curl": f'curl -sS -o "{item.name}" "{url}"',
    }
