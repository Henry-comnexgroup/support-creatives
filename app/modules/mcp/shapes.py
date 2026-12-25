"""What tools send back to Claude. Each function copies only the fields it lists (an allow-list),
so a secret column added to a model later cannot slip out through a tool."""

from datetime import UTC, datetime
from typing import Any

from app.modules.chat.models import Conversation, Message
from app.modules.media.models import MediaItem, MediaType
from app.modules.media.service import format_size
from app.web.render import LOCAL_TZ


def local_iso(value: datetime | None) -> str | None:
    """ISO 8601 in Vietnam time (+07:00), the time the app shows everywhere."""
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(LOCAL_TZ).isoformat(timespec="seconds")


def media(item: MediaItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "name": item.name,
        "kind": item.kind,
        "format": item.format,
        "mime": item.mime,
        "size_bytes": item.size_bytes,
        "size": format_size(item.size_bytes),
        "width": item.width,
        "height": item.height,
        "duration_ms": item.duration_ms,
        "source": item.source,
        "type": {"id": item.type.id, "name": item.type.name} if item.type else None,
        "has_thumbnail": item.thumb_status == "ready" and item.thumb_format is not None,
        "created_at": local_iso(item.created_at),
    }


def media_type(kind: MediaType, files: int) -> dict[str, Any]:
    return {"id": kind.id, "name": kind.name, "files": files}


def conversation(row: Conversation) -> dict[str, Any]:
    return {
        "id": row.id,
        "title": row.title,
        "last_preview": row.last_preview,
        "last_message_at": local_iso(row.last_message_at),
        "created_at": local_iso(row.created_at),
    }


def message(row: Message) -> dict[str, Any]:
    outgoing = row.direction == "out"
    return {
        "id": row.id,
        "direction": row.direction,
        "text": row.body,
        "status": row.status if outgoing else None,
        "error": row.error if outgoing else None,
        "note": row.delivery_note if outgoing else None,
        "media_ids": [link.media_id for link in row.media_links],
        "created_at": local_iso(row.created_at),
    }

