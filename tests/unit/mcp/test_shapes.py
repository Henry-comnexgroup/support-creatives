"""What tools send back: only the fields listed here, times in Vietnam time."""

from datetime import UTC, datetime

from app.modules.chat.models import Conversation, Message, MessageMedia
from app.modules.mcp import shapes
from app.modules.media.models import MediaItem, MediaType

WHEN = datetime(2026, 12, 26, 1, 30, tzinfo=UTC)


def test_times_are_iso_in_vietnam_time() -> None:
    assert shapes.local_iso(WHEN) == "2026-12-26T08:30:00+07:00"
    assert shapes.local_iso(WHEN.replace(tzinfo=None)) == "2026-12-26T08:30:00+07:00"
    assert shapes.local_iso(None) is None


def _item(**extra: object) -> MediaItem:
    values: dict[str, object] = {
        "id": 5,
        "sha256": "a" * 64,
        "kind": "image",
        "format": "png",
        "mime": "image/png",
        "original_name": "goc.png",
        "name": "canh-1.png",
        "name_key": "canh-1.png",
        "size_bytes": 2048,
        "width": 1080,
        "height": 1920,
        "duration_ms": None,
        "thumb_status": "ready",
        "thumb_format": "webp",
        "source": "upload",
        "created_by_id": 1,
        "created_at": WHEN,
        "type_id": 3,
    }
    item = MediaItem(**(values | extra))
    item.type = MediaType(id=3, name="Cảnh", name_key="canh")
    return item


def test_a_media_item() -> None:
    assert shapes.media(_item()) == {
        "id": 5,
        "name": "canh-1.png",
        "kind": "image",
        "format": "png",
        "mime": "image/png",
        "size_bytes": 2048,
        "size": "2,0 KB",
        "width": 1080,
        "height": 1920,
        "duration_ms": None,
        "source": "upload",
        "type": {"id": 3, "name": "Cảnh"},
        "has_thumbnail": True,
        "created_at": "2026-12-26T08:30:00+07:00",
    }


def test_a_media_item_without_type_or_thumbnail() -> None:
    item = _item(thumb_status="pending", thumb_format=None, type_id=None)
    item.type = None
    shaped = shapes.media(item)
    assert shaped["type"] is None
    assert shaped["has_thumbnail"] is False
    assert "sha256" not in shaped and "original_name" not in shaped


def test_a_media_type_with_its_count() -> None:
    assert shapes.media_type(MediaType(id=3, name="Cảnh", name_key="canh"), 12) == {
        "id": 3,
        "name": "Cảnh",
        "files": 12,
    }


def test_a_conversation() -> None:
    conversation = Conversation(
        id=9,
        owner_id=1,
        title="Hội thoại 1",
        title_key="hội thoại 1",
        last_message_at=WHEN,
        last_preview="Chào",
        created_at=WHEN,
    )
    assert shapes.conversation(conversation) == {
        "id": 9,
        "title": "Hội thoại 1",
        "last_preview": "Chào",
        "last_message_at": "2026-12-26T08:30:00+07:00",
        "created_at": "2026-12-26T08:30:00+07:00",
    }


def test_an_outgoing_message() -> None:
    message = Message(
        id=11,
        conversation_id=9,
        direction="out",
        body="Tạo video",
        status="failed",
        error="Hết lượt",
        delivery_note=None,
        external_id="job-1",
        created_at=WHEN,
        media_links=[MessageMedia(position=0, media_id=5), MessageMedia(position=1, media_id=8)],
    )
    assert shapes.message(message) == {
        "id": 11,
        "direction": "out",
        "text": "Tạo video",
        "status": "failed",
        "error": "Hết lượt",
        "note": None,
        "media_ids": [5, 8],
        "created_at": "2026-12-26T08:30:00+07:00",
    }


def test_an_incoming_message_has_no_status() -> None:
    message = Message(
        id=12, conversation_id=9, direction="in", body="", created_at=WHEN, media_links=[]
    )
    shaped = shapes.message(message)
    assert shaped["direction"] == "in"
    assert shaped["status"] is None
    assert "external_id" not in shaped
