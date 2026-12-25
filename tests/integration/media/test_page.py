import re
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.media.models import MediaItem
from tests.integration.media.conftest import add_item

OpenClient = Callable[..., TestClient]
START = datetime(2026, 12, 25, 1, 0, tzinfo=UTC)


def tile_ids(html: str) -> list[int]:
    return [int(n) for n in re.findall(r'class="mt [^"]*" data-media-id="(\d+)"', html)]


def add_at(db: Session, minutes: int, name: str, **values: object) -> MediaItem:
    return add_item(db, name, created_at=START + timedelta(minutes=minutes), **values)


def video(db: Session, minutes: int, name: str) -> MediaItem:
    return add_at(db, minutes, name, kind="video", format="mp4", mime="video/mp4")


def test_the_page_shows_the_totals_in_the_filter_row_and_newest_first(
    client: TestClient, db: Session
) -> None:
    old = add_at(db, 1, "cũ.jpg", size_bytes=1024**3)
    new = video(db, 2, "mới.mp4")

    html = client.get("/media").text

    assert "<h1>Kho media</h1>" in html
    assert '<span class="muted media-stats">2 tệp · 1,0 GB</span>' in html
    assert "Kho dùng chung" not in html  # D26: no note under the title
    assert tile_ids(html) == [new.id, old.id]
    assert "/static/js/media.js" in html


def test_filter_by_kind_and_search_without_accents(client: TestClient, db: Session) -> None:
    photo = add_at(db, 1, "Áo beige.jpg")
    clip = video(db, 2, "Áo beige quay.mp4")
    add_at(db, 3, "quần.jpg")

    assert tile_ids(client.get("/media?kind=video").text) == [clip.id]
    assert tile_ids(client.get("/media?kind=image&q=ao").text) == [photo.id]
    assert tile_ids(client.get("/media?q=AO%20BEIGE").text) == [clip.id, photo.id]
    assert tile_ids(client.get("/media?kind=audio").text) == tile_ids(client.get("/media").text)


def test_sixty_tiles_per_page(client: TestClient, db: Session) -> None:
    items = [add_at(db, n, f"anh-{n:02d}.jpg") for n in range(61)]

    first = client.get("/media").text
    second = client.get("/media?page=2").text

    assert len(tile_ids(first)) == 60
    assert tile_ids(second) == [items[0].id]
    assert 'aria-label="Phân trang"' in first


def test_entries_follow_the_filter_in_the_page_order_across_every_page(
    client: TestClient, db: Session
) -> None:
    items = [add_at(db, n, f"anh-{n:02d}.jpg") for n in range(62)]
    video(db, 99, "clip.mp4")

    entries = client.get("/media/entries?kind=image").json()

    assert [e["id"] for e in entries] == [item.id for item in reversed(items)]
    assert entries[0]["download_url"] == f"/media/{items[-1].id}/download"


def test_the_grid_alone_answers_an_htmx_filter(client: TestClient, db: Session) -> None:
    add_at(db, 1, "a.jpg")

    response = client.get(
        "/media?kind=image", headers={"HX-Request": "true", "HX-Target": "media-grid"}
    )

    assert "<html" not in response.text
    assert 'data-entries-url="/media/entries?kind=image"' in response.text


def test_empty_store_and_empty_filter_say_different_things(client: TestClient, db: Session) -> None:
    empty = client.get("/media").text
    add_at(db, 1, "a.jpg")
    no_match = client.get("/media?q=khong-co").text

    assert "Kho chưa có tệp nào." in empty
    assert "Ảnh và video gửi trong Chat sẽ nằm ở đây." not in empty  # D26: no hint line
    assert "Không có tệp nào khớp bộ lọc." in no_match
    assert "Thử bỏ bớt điều kiện lọc hoặc tìm tên khác." not in no_match


def test_only_who_may_upload_fills_missing_thumbnails(client_with: OpenClient, db: Session) -> None:
    add_at(db, 1, "a.jpg")

    assert "data-fill" in client_with("media.view", "media.upload").get("/media").text
    assert "data-fill" not in client_with("media.view").get("/media").text


def test_the_store_needs_media_view(client_with: OpenClient) -> None:
    nobody = client_with()
    viewer = client_with("media.view")

    assert nobody.get("/media").status_code == 403
    assert nobody.get("/media/entries").status_code == 403
    assert 'href="/media"' not in nobody.get("/").text
    assert 'href="/media"' in viewer.get("/").text
