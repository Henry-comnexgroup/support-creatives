import asyncio
import errno
import hashlib
from collections.abc import AsyncIterator, Callable, Iterator
from urllib.parse import quote

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.media import service, storage
from app.modules.media.models import MediaItem
from app.modules.media.service import store_upload
from tests.integration.media.test_service import PNG, WEBM, tmp_files

WEBP_THUMB = b"RIFF\x1a\x00\x00\x00WEBPVP8 " + bytes(range(200))
JPEG_THUMB = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + bytes(range(200))
OpenClient = Callable[..., TestClient]


def upload(
    client: TestClient, content: bytes, name: str = "Áo beige.png", **headers: str
) -> Response:

    return client.post(
        "/media/uploads",
        content=content,
        headers={"X-Filename": quote(name), "X-Media-Source": "upload"} | headers,
    )


def rows(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(MediaItem)) or 0


def test_uploading_an_image_answers_with_its_entry(client: TestClient, db: Session) -> None:
    response = upload(client, PNG)

    body = response.json()
    assert response.status_code == 201
    assert body["existed"] is False
    assert (body["kind"], body["format"], body["name"]) == ("image", "png", "Áo beige.png")
    assert body["thumb_status"] == "pending"
    assert body["download_url"] == f"/media/{body['id']}/download"
    assert db.get(MediaItem, body["id"]) is not None


def test_uploading_the_same_content_again_answers_200_with_the_first_row(
    client: TestClient, db: Session
) -> None:
    first = upload(client, PNG).json()

    again = upload(client, PNG, "ten khac.png", **{"X-Media-Source": "paste"})

    assert again.status_code == 200
    assert again.json()["id"] == first["id"]
    assert again.json()["existed"] is True
    assert rows(db) == 1


def test_a_pasted_image_is_marked_as_pasted(client: TestClient, db: Session) -> None:
    body = upload(client, PNG, "", **{"X-Media-Source": "paste"}).json()

    item = db.get(MediaItem, body["id"])
    assert item is not None
    assert item.source == "paste"
    assert item.original_name.startswith("anh-dan-")


def test_an_unknown_source_is_refused(client: TestClient) -> None:
    response = upload(client, PNG, **{"X-Media-Source": "incoming"})

    assert response.status_code == 422


@pytest.mark.parametrize(
    ("content", "name"),
    [
        (b"%PDF-1.7\n" + b"x" * 2000, "checklist.pdf"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"><script>x</script></svg>', "logo.svg"),
        ("đây là văn bản, không phải ảnh".encode() * 50, "doi-duoi.jpg"),
    ],
)
def test_anything_but_an_image_or_a_video_is_refused_with_415(
    client: TestClient, db: Session, settings: Settings, content: bytes, name: str
) -> None:
    response = upload(client, content, name)

    assert response.status_code == 415
    assert response.json() == {"error": "Chỉ nhận ảnh và video"}
    assert rows(db) == 0
    assert tmp_files(settings) == []


def test_a_large_upload_is_streamed_and_hashed_whole(client: TestClient, db: Session) -> None:
    block = bytes(range(256)) * 4096  # 1 MiB
    size_mb = 64
    digest = hashlib.sha256(WEBM)
    for _ in range(size_mb):
        digest.update(block)

    def body() -> Iterator[bytes]:
        yield WEBM
        for _ in range(size_mb):
            yield block

    response = client.post(
        "/media/uploads",
        content=body(),
        headers={"X-Filename": "big.webm", "X-Media-Source": "upload"},
    )

    item = db.get(MediaItem, response.json()["id"])
    assert response.status_code == 201
    assert item is not None
    assert item.sha256 == digest.hexdigest()
    assert item.size_bytes == len(WEBM) + size_mb * len(block)


def test_a_full_disk_answers_507(
    client: TestClient, db: Session, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    def no_space(self: object, data: bytes) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(service._Receiver, "_write_raw", no_space)

    response = upload(client, PNG, "to.png")

    assert response.status_code == 507
    assert response.json() == {"error": "Ổ đĩa đầy, không lưu được to.png"}
    assert rows(db) == 0
    assert tmp_files(settings) == []


def test_a_request_body_that_breaks_midway_leaves_nothing(
    app: FastAPI, db: Session, settings: Settings
) -> None:
    async def broken() -> AsyncIterator[bytes]:
        yield PNG[:600]
        raise ConnectionResetError("client went away")

    with pytest.raises(ConnectionResetError):
        asyncio.run(store_upload(db, settings, broken(), "a.png", source="upload"))

    assert rows(db) == 0
    assert tmp_files(settings) == []


def put_thumb(
    client: TestClient, media_id: int, content: bytes = WEBP_THUMB, **headers: str
) -> Response:
    return client.put(
        f"/media/{media_id}/thumb",
        content=content,
        headers={"X-Width": "1080", "X-Height": "1920", "X-Duration-Ms": "10400"} | headers,
    )


def test_a_thumbnail_is_accepted_once(client: TestClient, db: Session, settings: Settings) -> None:
    media_id = upload(client, WEBM, "clip.webm").json()["id"]

    first = put_thumb(client, media_id)
    second = put_thumb(client, media_id, JPEG_THUMB)

    item = db.get(MediaItem, media_id)
    assert first.status_code == 200
    assert first.json()["thumb_status"] == "ready"
    assert first.json()["duration_label"] == "0:10"
    assert second.status_code == 409
    assert item is not None
    assert (item.thumb_status, item.thumb_format) == ("ready", "webp")
    assert (item.width, item.height, item.duration_ms) == (1080, 1920, 10400)
    assert storage.thumb_path(settings.data_dir, item.sha256, "webp").read_bytes() == WEBP_THUMB


def test_an_image_thumbnail_needs_no_duration(client: TestClient, db: Session) -> None:
    media_id = upload(client, PNG).json()["id"]

    response = client.put(
        f"/media/{media_id}/thumb",
        content=JPEG_THUMB,
        headers={"X-Width": "640", "X-Height": "480"},
    )

    item = db.get(MediaItem, media_id)
    assert response.status_code == 200
    assert item is not None
    assert (item.thumb_format, item.duration_ms) == ("jpeg", None)


@pytest.mark.parametrize(
    ("content", "headers"),
    [
        (PNG, {}),
        (b"RIFF\x1a\x00\x00\x00WEBPVP8 " + b"\x00" * (1024 * 1024 + 1), {}),
        (WEBP_THUMB, {"X-Width": "-5"}),
        (WEBP_THUMB, {"X-Height": "abc"}),
        (WEBP_THUMB, {"X-Width": "0"}),
        (WEBP_THUMB, {"X-Duration-Ms": "-1"}),
        (WEBP_THUMB, {"X-Width": "100001"}),
    ],
)
def test_a_bad_thumbnail_is_refused_with_422(
    client: TestClient, db: Session, content: bytes, headers: dict[str, str]
) -> None:
    media_id = upload(client, WEBM, "clip.webm").json()["id"]

    response = put_thumb(client, media_id, content, **headers)

    item = db.get(MediaItem, media_id)
    assert response.status_code == 422
    assert item is not None
    assert item.thumb_status == "pending"


def test_a_file_the_browser_cannot_decode_is_marked_unsupported_once(
    client: TestClient, db: Session
) -> None:
    media_id = upload(client, WEBM, "clip.webm").json()["id"]

    first = client.post(f"/media/{media_id}/thumb-unsupported")
    second = client.post(f"/media/{media_id}/thumb-unsupported")
    late_thumb = put_thumb(client, media_id)

    assert first.status_code == 200
    assert first.json()["thumb_status"] == "unsupported"
    assert second.status_code == 409
    assert late_thumb.status_code == 409


def test_the_thumbnail_is_served_with_a_long_cache(client: TestClient) -> None:
    media_id = upload(client, WEBM, "clip.webm").json()["id"]
    pending = client.get(f"/media/{media_id}/thumb")
    put_thumb(client, media_id)

    response = client.get(f"/media/{media_id}/thumb")

    assert pending.status_code == 404
    assert response.status_code == 200
    assert response.content == WEBP_THUMB
    assert response.headers["content-type"] == "image/webp"
    assert "immutable" in response.headers["cache-control"]


def test_the_original_is_served_with_ranges_and_never_sniffed_or_scripted(
    client: TestClient,
) -> None:
    media_id = upload(client, WEBM, "clip.webm").json()["id"]

    whole = client.get(f"/media/{media_id}/file")
    part = client.get(f"/media/{media_id}/file", headers={"Range": "bytes=0-99"})

    assert whole.status_code == 200
    assert whole.content == WEBM
    assert whole.headers["content-type"] == "video/webm"
    assert part.status_code == 206
    assert part.content == WEBM[:100]
    for response in (whole, part):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["content-security-policy"] == "sandbox"


def test_a_download_keeps_the_original_name(client: TestClient) -> None:
    media_id = upload(client, PNG, "Áo beige.png").json()["id"]

    response = client.get(f"/media/{media_id}/download")

    assert response.status_code == 200
    assert response.content == PNG
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert "filename*=utf-8''%C3%81o%20beige.png" in disposition


def test_an_unknown_id_or_a_missing_file_is_404(
    client: TestClient, db: Session, settings: Settings
) -> None:
    media_id = upload(client, PNG).json()["id"]
    item = db.get(MediaItem, media_id)
    assert item is not None
    storage.original_path(settings.data_dir, item.sha256).unlink()

    assert client.get("/media/999999/file").status_code == 404
    assert client.get("/media/999999/download").status_code == 404
    assert put_thumb(client, 999999).status_code == 404
    assert client.get(f"/media/{media_id}/file").status_code == 404
    assert client.get(f"/media/{media_id}/download").status_code == 404


def test_reading_needs_media_view(client: TestClient, client_with: OpenClient) -> None:
    media_id = upload(client, PNG).json()["id"]
    put_thumb(client, media_id)
    nobody = client_with()
    viewer = client_with("media.view")

    for path in ("thumb", "file", "download"):
        assert nobody.get(f"/media/{media_id}/{path}").status_code == 403
        assert viewer.get(f"/media/{media_id}/{path}").status_code == 200


def test_writing_needs_media_upload(client: TestClient, client_with: OpenClient) -> None:
    media_id = upload(client, WEBM, "clip.webm").json()["id"]
    viewer = client_with("media.view")
    uploader = client_with("media.upload")

    assert upload(viewer, PNG).status_code == 403
    assert put_thumb(viewer, media_id).status_code == 403
    assert viewer.post(f"/media/{media_id}/thumb-unsupported").status_code == 403
    assert upload(uploader, JPEG_THUMB + b"\x00" * 600, "b.jpg").status_code == 201


def test_writing_without_the_csrf_header_is_refused(client: TestClient, db: Session) -> None:
    del client.headers["X-CSRF-Token"]

    response = upload(client, PNG)

    assert response.status_code == 403
    assert rows(db) == 0
