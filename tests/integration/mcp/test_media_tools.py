"""Media tools: search, types, one file (with a picture), upload and download links."""

import base64
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.media import service as media_service
from app.modules.media.models import MediaItem
from tests.integration.mcp.conftest import TokenFor
from tests.integration.media.conftest import add_item
from tests.support.mcp_client import McpTestClient, error_text

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "media"


def _store(app: FastAPI, name: str, *, user_id: int | None = None) -> MediaItem:
    with app.state.sessionmaker() as db, (FIXTURES / name).open("rb") as stream:
        return media_service.store_file(
            db, app.state.settings, stream, name, "upload", user_id
        ).item


def test_search_media_filters_and_pages(app: FastAPI, token_for: TokenFor) -> None:
    with app.state.sessionmaker() as db:
        kind = media_service.create_type(db, "Cảnh", None)
        add_item(db, "ao-do.jpg", type_id=kind.id)
        add_item(db, "ao-xanh.jpg")
        add_item(db, "clip.mp4", kind="video", format="mp4", mime="video/mp4", source="incoming")
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        everything = mcp.data("search_media")
        shirts = mcp.data("search_media", {"query": "ao"})
        videos = mcp.data("search_media", {"kind": "video"})
        typed = mcp.data("search_media", {"type_id": kind.id})
        incoming = mcp.data("search_media", {"source": "incoming"})
    assert everything["total"] == 3
    assert everything["page"] == 1 and everything["has_more"] is False
    assert {item["name"] for item in shirts["items"]} == {"ao-do.jpg", "ao-xanh.jpg"}
    assert [item["name"] for item in videos["items"]] == ["clip.mp4"]
    assert [item["name"] for item in typed["items"]] == ["ao-do.jpg"]
    assert typed["items"][0]["type"] == {"id": kind.id, "name": "Cảnh"}
    assert [item["name"] for item in incoming["items"]] == ["clip.mp4"]


def test_search_media_says_when_more_pages_follow(app: FastAPI, token_for: TokenFor) -> None:
    with app.state.sessionmaker() as db:
        for n in range(61):
            add_item(db, f"anh-{n}.jpg")
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        first = mcp.data("search_media")
        second = mcp.data("search_media", {"page": 2})
    assert len(first["items"]) == 60 and first["has_more"] is True
    assert len(second["items"]) == 1 and second["has_more"] is False
    assert first["pages"] == 2


def test_list_media_types(app: FastAPI, token_for: TokenFor) -> None:
    with app.state.sessionmaker() as db:
        kind = media_service.create_type(db, "Mẫu", None)
        add_item(db, "a.jpg", type_id=kind.id)
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        types = mcp.data("list_media_types")
    assert types == {"types": [{"id": kind.id, "name": "Mẫu", "files": 1}]}


def test_get_media_sends_the_thumbnail_when_there_is_one(app: FastAPI, token_for: TokenFor) -> None:
    item = _store(app, "clip.mp4")
    thumb = (FIXTURES / "photo.jpg").read_bytes()
    with app.state.sessionmaker() as db:
        loaded = db.get(MediaItem, item.id)
        assert loaded is not None
        media_service.store_thumb(db, app.state.settings, loaded, thumb, 320, 180, 2000)
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        result = mcp.call("get_media", {"media_id": item.id})
    assert not result.is_error
    images = [block for block in result.content if block.type == "image"]
    assert len(images) == 1
    assert base64.b64decode(images[0].data) == thumb
    assert result.structured_content is not None
    assert result.structured_content["id"] == item.id


def test_get_media_sends_a_small_image_itself(app: FastAPI, token_for: TokenFor) -> None:
    item = _store(app, "photo.jpg")
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        result = mcp.call("get_media", {"media_id": item.id})
    images = [block for block in result.content if block.type == "image"]
    assert len(images) == 1
    assert images[0].mime_type == "image/jpeg"


def test_get_media_of_a_video_without_thumbnail_has_no_picture(
    app: FastAPI, token_for: TokenFor
) -> None:
    item = _store(app, "clip.mp4")
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        result = mcp.call("get_media", {"media_id": item.id})
    assert not result.is_error
    assert [block.type for block in result.content] == ["text"]


def test_get_media_of_an_unknown_file(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        result = mcp.call("get_media", {"media_id": 999})
    assert result.is_error
    assert "Không tìm thấy tệp trong kho." in error_text(result)


def test_upload_then_download_through_links(app: FastAPI, token_for: TokenFor) -> None:
    user, token = token_for("media.view", "media.upload")
    photo = (FIXTURES / "photo.jpg").read_bytes()
    with McpTestClient(app, token, base_url="http://192.168.1.20:8000") as mcp:
        link = mcp.data("create_upload_link")
        assert link["url"].startswith("http://192.168.1.20:8000/mcp/upload/")
        assert link["max_files"] == 10
        assert link["url"] in link["curl"]
        http = TestClient(app, base_url="http://192.168.1.20:8000")
        path = link["url"].removeprefix("http://192.168.1.20:8000")
        stored = http.post(path, files={"file": ("ảnh mẫu.jpg", photo, "image/jpeg")})
        again = http.post(path, files={"file": ("lần 2.jpg", photo, "image/jpeg")})
        down = mcp.data("get_download_link", {"media_id": stored.json()["media_id"]})
        fetched = http.get(down["url"].removeprefix("http://192.168.1.20:8000"))

    assert stored.status_code == 200
    assert stored.json()["kind"] == "image"
    assert stored.json()["duplicate"] is False
    assert again.json() == stored.json() | {"duplicate": True}
    with app.state.sessionmaker() as db:
        item = db.get(MediaItem, stored.json()["media_id"])
        assert item is not None
        assert item.created_by_id == user.id
        assert item.source == "upload"
    assert down["name"] == "ảnh mẫu.jpg"
    assert down["url"] in down["curl"]
    assert fetched.status_code == 200
    assert fetched.content == photo


def test_get_download_link_of_an_unknown_file(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        result = mcp.call("get_download_link", {"media_id": 999})
    assert result.is_error
    assert "Không tìm thấy tệp trong kho." in error_text(result)


def test_upload_link_needs_media_upload(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("media.view")
    with McpTestClient(app, token) as mcp:
        assert "create_upload_link" not in mcp.tools()
        assert "search_media" in mcp.tools()
