"""What tools send back to Claude. Each function copies only the fields it lists (an allow-list),
so a secret column added to a model later cannot slip out through a tool."""

from datetime import UTC, datetime
from typing import Any

from app.modules.chat.models import Conversation, Message
from app.modules.gmail_accounts.models import STATUS_LABELS as GMAIL_STATUS_LABELS
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.media.models import MediaItem, MediaType
from app.modules.media.service import format_size
from app.modules.proxies.models import Proxy
from app.modules.xpaths.models import XPath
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


def proxy_ref(row: Proxy | None) -> dict[str, Any] | None:
    """A proxy as another row mentions it: never its login."""
    if row is None:
        return None
    return {
        "id": row.id,
        "name": row.name or f"{row.host}:{row.port}",
        "status": row.status,
        "exit_ip": row.exit_ip,
        "country": row.country_code,
    }


def proxy(row: Proxy, profiles: int) -> dict[str, Any]:
    return (proxy_ref(row) or {}) | {
        "scheme": row.scheme,
        "host": row.host,
        "port": row.port,
        "latency_ms": row.latency_ms,
        "last_checked_at": local_iso(row.last_checked_at),
        "profiles": profiles,
    }


def profile(row: Any, run: Any | None) -> dict[str, Any]:
    """A profiles.service ProfileRow and its browser RunState (None: closed). No fingerprint."""
    item = row.profile
    return {
        "id": item.id,
        "name": item.name,
        "os": item.os,
        "notes": item.notes,
        "proxy": proxy_ref(row.proxy),
        "gmail_emails": list(row.emails),
        "browser": run.state if run is not None else "closed",
        "browser_reason": run.reason if run is not None else None,
        "last_opened_at": local_iso(item.last_opened_at),
        "created_at": local_iso(item.created_at),
    }


def gmail(account: GmailAccount, profile_name: str | None) -> dict[str, Any]:
    return {
        "id": account.id,
        "email": account.email,
        "status": account.status,
        "status_label": GMAIL_STATUS_LABELS.get(account.status, account.status),
        "profile": profile_name,
        "has_2fa": account.has_totp,
        "created_at": local_iso(account.created_at),
    }


def xpath(row: XPath) -> dict[str, Any]:
    return {
        "code": row.code,
        "group": row.code.split(".", 1)[0],
        "description": row.description,
        "value": row.value,
        "updated_at": local_iso(row.updated_at),
    }


def muse_gmail(choice: Any) -> dict[str, Any]:
    """A muse-bridge Choice: the Gmail as the chat picker shows it. Never its cookies or proxy."""
    account = choice.account
    return {
        "gmail_id": account.gmail_id,
        "email": account.email,
        "profile": account.profile_name,
        "state": account.state,
        "label": choice.label,
        "resting": choice.resting,
        "blocked_until": local_iso(account.blocked_until),
    }
