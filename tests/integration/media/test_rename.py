"""D31: rename a file in the store; the extension and the name it was uploaded with stay."""

import os
from collections.abc import Callable
from urllib.parse import quote

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.media.models import MediaItem
from app.text import search_key
from tests.integration.media.test_routes import upload
from tests.integration.media.test_service import PNG

OpenClient = Callable[..., TestClient]


def own_png() -> bytes:
    return PNG + os.urandom(16)  # the store keeps one row per content


def test_rename_keeps_the_extension_and_the_upload_name(client: TestClient, db: Session) -> None:
    content = own_png()
    media_id = upload(client, content, "IMG_1234.png").json()["id"]

    response = client.post(f"/media/{media_id}/name", data={"name": "  Áo beige mặt trước "})

    assert response.status_code == 200
    entry = response.json()
    assert entry["name"] == "Áo beige mặt trước.png"
    assert entry["base_name"] == "Áo beige mặt trước"
    assert entry["extension"] == ".png"
    assert entry["original_name"] == "IMG_1234.png"
    item = db.get(MediaItem, media_id)
    db.refresh(item)
    assert item.name == "Áo beige mặt trước.png" and item.original_name == "IMG_1234.png"
    assert item.name_key == search_key("Áo beige mặt trước.png")


def test_the_new_name_is_searched_and_downloaded(client: TestClient) -> None:
    content = own_png()
    media_id = upload(client, content, "IMG_1234.png").json()["id"]
    client.post(f"/media/{media_id}/name", data={"name": "Áo beige mặt trước"})

    found = client.get("/media?q=ao beige mat").text
    gone = client.get("/media?q=IMG_1234").text
    download = client.get(f"/media/{media_id}/download")

    assert f'data-media-id="{media_id}"' in found
    assert f'data-media-id="{media_id}"' not in gone
    assert download.content == content
    quoted = quote("Áo beige mặt trước.png")
    assert f"filename*=utf-8''{quoted}" in download.headers["content-disposition"]


def test_uploading_the_same_content_again_keeps_the_new_name(client: TestClient) -> None:
    content = own_png()
    media_id = upload(client, content, "IMG_1234.png").json()["id"]
    client.post(f"/media/{media_id}/name", data={"name": "Tên mới"})

    again = upload(client, content, "IMG_9999.png").json()

    assert again["id"] == media_id and again["name"] == "Tên mới.png"


def test_a_bad_name_is_refused_with_its_reason(client: TestClient) -> None:
    media_id = upload(client, own_png(), "a.png").json()["id"]

    empty = client.post(f"/media/{media_id}/name", data={"name": "  "})
    long = client.post(f"/media/{media_id}/name", data={"name": "x" * 201})

    assert empty.status_code == 422 and empty.json() == {"error": "Tên tệp không được trống"}
    assert long.status_code == 422 and "200" in long.json()["error"]
    disposition = client.get(f"/media/{media_id}/download").headers["content-disposition"]
    assert 'filename="a.png"' in disposition


def test_renaming_needs_media_manage_and_the_csrf_token(
    client: TestClient, client_with: OpenClient
) -> None:
    media_id = upload(client, own_png(), "a.png").json()["id"]
    viewer = client_with("media.view", "media.upload")
    del client.headers["X-CSRF-Token"]

    assert viewer.post(f"/media/{media_id}/name", data={"name": "b"}).status_code == 403
    assert client.post(f"/media/{media_id}/name", data={"name": "b"}).status_code == 403
    manager = client_with("media.manage")
    assert manager.post("/media/99999/name", data={"name": "b"}).status_code == 404
