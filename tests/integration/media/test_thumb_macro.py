from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.modules.media.service import viewer_entry
from tests.integration.media.conftest import add_item


def tile(app: FastAPI, entry: dict[str, object], fill: bool = False) -> str:
    template = app.state.templates.env.from_string(
        '{% from "media/_macros.html" import media_thumb %}{{ media_thumb(entry, fill) }}'
    )
    return template.render(entry=entry, fill=fill)


def test_a_ready_image_shows_its_thumbnail_and_a_download_link(app: FastAPI, db: Session) -> None:
    item = add_item(db, "áo.jpg", thumb_status="ready", thumb_format="webp", width=640, height=480)

    html = tile(app, viewer_entry(item))

    assert f'<img src="/media/{item.id}/thumb"' in html
    assert 'width="640" height="480"' in html
    assert f'href="/media/{item.id}/download" download' in html
    assert 'aria-label="Xem áo.jpg"' in html
    assert 'data-thumb-status="ready"' in html
    assert "mt-play" not in html and "mt-dur" not in html and "data-fill" not in html


def test_a_video_shows_a_play_mark_and_its_duration(app: FastAPI, db: Session) -> None:
    item = add_item(
        db,
        "clip.mp4",
        kind="video",
        format="mp4",
        mime="video/mp4",
        thumb_status="ready",
        thumb_format="webp",
        duration_ms=10_400,
    )

    html = tile(app, viewer_entry(item))

    assert "mt-play" in html
    assert '<span class="mt-dur">0:10</span>' in html


def test_a_pending_tile_is_a_placeholder_filled_only_by_who_may_upload(
    app: FastAPI, db: Session
) -> None:
    item = add_item(db, "clip.webm", kind="video", format="webm", mime="video/webm")

    for_uploader = tile(app, viewer_entry(item), fill=True)
    for_viewer = tile(app, viewer_entry(item), fill=False)

    assert "<img" not in for_uploader
    assert 'class="mt-ph"' in for_uploader
    assert "data-fill" in for_uploader
    assert f'data-file-url="/media/{item.id}/file"' in for_uploader
    assert "data-fill" not in for_viewer


def test_an_undecodable_file_shows_its_format(app: FastAPI, db: Session) -> None:
    item = add_item(
        db, "IMG_0001.HEIC", format="heic", mime="image/heic", thumb_status="unsupported"
    )

    html = tile(app, viewer_entry(item), fill=True)

    assert '<span class="mt-fmt">HEIC</span>' in html
    assert "data-fill" not in html
    assert "<img" not in html


def test_names_are_escaped(app: FastAPI, db: Session) -> None:
    item = add_item(db, '<img src=x onerror="alert(1)">.png')

    html = tile(app, viewer_entry(item))

    assert "<img src=x" not in html
    assert "&lt;img src=x onerror=&#34;alert(1)&#34;&gt;.png" in html
