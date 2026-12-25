import base64
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page

from app.modules.media.models import MediaItem
from tests.unit.media.test_sniff import ftyp

pytestmark = pytest.mark.browser
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"

UPLOAD = """
async ({ b64, name, mime, source }) => {
  const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  const file = new File([bytes], name, { type: mime });
  const progress = [];
  try {
    const onProgress = (sent, total) => progress.push([sent, total]);
    const entry = await Media.upload(file, { source, onProgress }).done;
    return { entry, progress };
  } catch (error) {
    return { error: error.message, status: error.status, aborted: error.aborted };
  }
}
"""


def media_page(page_as: Callable[..., Page]) -> Page:
    page = page_as("member")
    page.goto("/")
    page.add_script_tag(url="/static/js/media.js")
    page.wait_for_function("() => window.Media !== undefined")
    return page


def upload(page: Page, content: bytes, name: str, mime: str, source: str = "upload") -> Any:
    payload = {
        "b64": base64.b64encode(content).decode(),
        "name": name,
        "mime": mime,
        "source": source,
    }
    return page.evaluate(UPLOAD, payload)


def row(app: FastAPI, media_id: int) -> MediaItem:
    with app.state.sessionmaker() as db:
        item = db.get(MediaItem, media_id)
        assert item is not None
        return item


def test_an_image_gets_its_thumbnail_and_sizes(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    page = media_page(page_as)

    result = upload(page, (FIXTURES / "bars.png").read_bytes(), "bars.png", "image/png")

    entry = result["entry"]
    item = row(live_app, entry["id"])
    assert entry["thumb_status"] == "ready"
    assert (item.thumb_status, item.thumb_format) == ("ready", "webp")
    assert (item.width, item.height, item.duration_ms) == (480, 320, None)
    assert result["progress"][-1] == [len((FIXTURES / "bars.png").read_bytes())] * 2


def test_a_video_gets_a_frame_its_sizes_and_its_duration(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    page = media_page(page_as)

    result = upload(page, (FIXTURES / "clip.webm").read_bytes(), "quay thử.webm", "video/webm")

    item = row(live_app, result["entry"]["id"])
    assert result["entry"]["duration_label"] == "0:03"
    assert (item.kind, item.thumb_status) == ("video", "ready")
    assert (item.width, item.height) == (360, 640)
    assert item.duration_ms is not None and abs(item.duration_ms - 3000) < 150
    assert item.original_name == "quay thử.webm"


def test_a_format_the_browser_cannot_decode_is_marked_unsupported(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    page = media_page(page_as)
    fake_heic = ftyp(b"heic", b"mif1", b"heic") + bytes(range(256)) * 8

    result = upload(page, fake_heic, "IMG_0001.HEIC", "image/heic")

    assert result["entry"]["thumb_status"] == "unsupported"
    assert row(live_app, result["entry"]["id"]).thumb_status == "unsupported"


def test_a_refused_file_rejects_with_the_server_message(page_as: Callable[..., Page]) -> None:
    page = media_page(page_as)

    result = upload(page, b"%PDF-1.7\n" + b"x" * 4000, "checklist.pdf", "image/jpeg")

    assert result == {"error": "Chỉ nhận ảnh và video", "status": 415, "aborted": False}


def test_an_upload_can_be_aborted(page_as: Callable[..., Page]) -> None:
    page = media_page(page_as)

    result = page.evaluate(
        """async () => {
          const bytes = new Uint8Array(40 * 1024 * 1024);
          const big = new File([bytes], 'to.webm', { type: 'video/webm' });
          const job = Media.upload(big);
          job.abort();
          try {
            await job.done;
            return 'resolved';
          } catch (e) {
            return e.aborted ? 'aborted' : e.message;
          }
        }"""
    )

    assert result == "aborted"


def test_only_images_and_videos_pass_the_browser_filter(page_as: Callable[..., Page]) -> None:
    page = media_page(page_as)

    verdicts = page.evaluate(
        """() => ['image/png', 'video/webm', 'image/svg+xml', 'application/pdf', 'text/plain', '']
             .map((type) => Media.isMediaFile(new File(['x'], 'f', { type })))"""
    )

    assert verdicts == [True, True, False, False, False, False]
