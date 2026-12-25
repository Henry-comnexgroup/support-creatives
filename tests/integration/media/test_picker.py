"""D29: pages of the store for the add-media modal, with tiles that pick instead of open."""

import html
import json
import re
from collections.abc import Callable

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.media import service
from tests.integration.media.test_page import add_at, tile_ids

OpenClient = Callable[..., TestClient]


def picked(text: str) -> list[int]:
    return [int(n) for n in re.findall(r'class="mt [^"]*" data-media-id="(\d+)"', text)]


def entries(text: str) -> list[dict[str, object]]:
    return [json.loads(html.unescape(raw)) for raw in re.findall(r"data-entry='([^']*)'", text)]


def test_pages_of_60_newest_first_say_whether_more_follow(client: TestClient, db: Session) -> None:
    ids = [add_at(db, minute, f"ảnh {minute}.jpg").id for minute in range(61)]

    first = client.get("/media/picker")
    second = client.get("/media/picker?page=2")
    third = client.get("/media/picker?page=3")

    assert first.status_code == 200
    assert picked(first.text) == ids[::-1][:60] and first.headers["X-Has-More"] == "1"
    assert picked(second.text) == [ids[0]] and second.headers["X-Has-More"] == "0"
    assert picked(third.text) == [] and third.headers["X-Has-More"] == "0"
    assert "<html" not in first.text


def test_the_picker_filters_like_the_store_page(client: TestClient, db: Session) -> None:
    shirts = service.create_type(db, "Mẫu áo", None)
    add_at(db, 1, "áo đỏ.jpg", type_id=shirts.id, source="paste")
    add_at(db, 2, "áo clip.mp4", kind="video", format="mp4", mime="video/mp4", type_id=shirts.id)
    add_at(db, 3, "quần.jpg")

    for query in (f"type={shirts.id}", "type=none", "source=paste", "kind=video", "q=ao"):
        assert picked(client.get(f"/media/picker?{query}").text) == tile_ids(
            client.get(f"/media?{query}").text
        ), query


def test_a_pick_tile_carries_its_entry_and_neither_opens_nor_downloads(
    client: TestClient, db: Session
) -> None:
    shirts = service.create_type(db, "Mẫu áo", None)
    item = add_at(db, 1, "áo 'đỏ' <1>.jpg", type_id=shirts.id)

    text = client.get("/media/picker").text

    (entry,) = entries(text)
    assert entry["id"] == item.id and entry["name"] == "áo 'đỏ' <1>.jpg"
    assert entry["type_name"] == "Mẫu áo"
    assert "data-media-pick" in text and 'aria-label="Chọn áo' in text
    assert "data-media-open" not in text and 'class="mt-dl"' not in text
    assert '<span class="mt-type">Mẫu áo</span>' in text and 'class="mt-cap"' in text


def test_the_picker_needs_media_view(client_with: OpenClient) -> None:
    assert client_with("media.upload").get("/media/picker").status_code == 403
    assert client_with("media.view").get("/media/picker").status_code == 200
