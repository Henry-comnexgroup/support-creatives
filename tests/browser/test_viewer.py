import io
import itertools
import os
import struct
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.media.service import store_file
from tests.unit.media.test_sniff import ftyp

pytestmark = pytest.mark.browser
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"
_colors = itertools.count(1)


def bmp(width: int = 48, height: int = 32) -> bytes:
    """A small 24-bit BMP of a colour no other call uses (the store keeps one row per content)."""
    n = next(_colors)
    row = bytes([200, n % 256, (n // 256) % 256]) * width
    padded = row + b"\x00" * ((4 - len(row) % 4) % 4)
    pixels = padded * height
    header = b"BM" + struct.pack("<IHHI", 54 + len(pixels), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    return header + dib + pixels


def put(app: FastAPI, content: bytes, name: str) -> int:
    with app.state.sessionmaker() as db:
        return store_file(db, app.state.settings, io.BytesIO(content), name, source="demo").item.id


def store_page(page_as: Callable[..., Page], query: str) -> Page:
    page = page_as("member")
    page.goto(f"/media?q={query}")
    return page


def open_tile(page: Page, media_id: int) -> None:
    page.locator(f'.mt[data-media-id="{media_id}"] .mt-open').click()


def test_walk_through_the_files_with_keys_buttons_and_the_strip(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    ids = [put(live_app, bmp(), f"vt-walk-{n}.bmp") for n in range(4)]  # shown newest first
    page = store_page(page_as, "vt-walk")
    viewer = page.locator("dialog.mv")
    count = viewer.locator(".mv-count")

    open_tile(page, ids[2])

    expect(viewer).to_be_visible()
    expect(count).to_have_text("2 / 4")
    expect(viewer.locator(".mv-name")).to_have_text("vt-walk-2.bmp")
    expect(viewer.locator(".mv-view img")).to_be_visible()
    page.keyboard.press("ArrowRight")
    expect(count).to_have_text("3 / 4")
    viewer.locator(".mv-prev").click()
    viewer.locator(".mv-prev").click()
    expect(count).to_have_text("1 / 4")
    expect(viewer.locator(".mv-prev")).to_be_disabled()
    viewer.locator(".mv-thumb").nth(3).click()
    expect(count).to_have_text("4 / 4")
    expect(viewer.locator(".mv-next")).to_be_disabled()
    expect(viewer.locator(".mv-thumb").nth(3)).to_have_attribute("aria-current", "true")

    page.keyboard.press("Escape")

    expect(viewer).to_be_hidden()
    focused = page.evaluate("document.activeElement.closest('.mt')?.dataset.mediaId")
    assert focused == str(ids[2])


def test_a_video_plays_and_stops_when_moving_on(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    put(live_app, bmp(), "vt-video-anh.bmp")
    clip = put(live_app, (FIXTURES / "short.webm").read_bytes(), "vt-video-clip.webm")
    page = store_page(page_as, "vt-video")
    viewer = page.locator("dialog.mv")

    open_tile(page, clip)

    expect(viewer.locator(".mv-view video")).to_be_visible()
    playing = "() => (document.querySelector('.mv-view video')?.currentTime || 0) > 0.2"
    page.wait_for_function(playing)
    page.keyboard.press("ArrowRight")
    expect(viewer.locator(".mv-view video")).to_have_count(0)
    expect(viewer.locator(".mv-view img")).to_be_visible()


def test_a_format_the_browser_cannot_show_offers_the_download(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    heic = put(live_app, ftyp(b"heic", b"mif1", b"heic") + os.urandom(3000), "vt-heic.HEIC")
    page = store_page(page_as, "vt-heic")
    viewer = page.locator("dialog.mv")

    open_tile(page, heic)

    notice = viewer.locator(".mv-notice")
    expect(notice).to_contain_text("Trình duyệt không xem trước được định dạng HEIC")
    expect(notice.get_by_role("link", name="Tải về")).to_have_attribute(
        "href", f"/media/{heic}/download"
    )


def test_download_keeps_the_original_name_and_content(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    content = bmp(20, 20)
    media_id = put(live_app, content, "vt-tải về ảnh.bmp")
    page = store_page(page_as, "vt-tai")
    open_tile(page, media_id)

    with page.expect_download() as info:
        page.locator("dialog.mv .mv-dl").click()

    download = info.value
    assert download.suggested_filename == "vt-tải về ảnh.bmp"
    assert Path(download.path()).read_bytes() == content


def test_a_page_can_add_its_own_button(page_as: Callable[..., Page], live_app: FastAPI) -> None:
    media_id = put(live_app, bmp(), "vt-action.bmp")
    page = store_page(page_as, "vt-action")
    page.wait_for_function("() => window.Media !== undefined")

    page.evaluate(
        """(id) => Media.openViewer({
          entries: document.querySelector('[data-entries-url]').dataset.entriesUrl,
          startId: id,
          actions: [{ label: 'Thử chọn', onClick: (entry, viewer) => {
            window.picked = entry.id;
            viewer.close();
          } }],
        })""",
        media_id,
    )
    page.locator("dialog.mv").get_by_role("button", name="Thử chọn").click()

    assert page.evaluate("window.picked") == media_id
    expect(page.locator("dialog.mv")).to_be_hidden()


def test_the_viewer_walks_past_the_last_tile_of_the_page(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    ids = [put(live_app, bmp(8, 8), f"vt-pages-{n:02d}.bmp") for n in range(62)]
    page = store_page(page_as, "vt-pages")
    expect(page.locator(".media-grid .mt")).to_have_count(60)
    viewer = page.locator("dialog.mv")

    open_tile(page, ids[2])  # the 60th tile: newest first, so the third file stored
    expect(viewer.locator(".mv-count")).to_have_text("60 / 62")
    page.keyboard.press("ArrowRight")

    expect(viewer.locator(".mv-count")).to_have_text("61 / 62")
    expect(viewer.locator(".mv-name")).to_have_text("vt-pages-01.bmp")
