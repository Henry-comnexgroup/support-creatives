import re
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.media.models import MediaItem
from app.modules.media.service import store_file

pytestmark = pytest.mark.browser
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"


def stored(app: FastAPI, name: str, as_name: str) -> int:
    """A file put in the store from code (like an incoming message): no thumbnail yet."""
    with app.state.sessionmaker() as db, (FIXTURES / name).open("rb") as stream:
        return store_file(db, app.state.settings, stream, as_name, source="demo").item.id


def status(app: FastAPI, media_id: int) -> str:
    with app.state.sessionmaker() as db:
        item = db.get(MediaItem, media_id)
        assert item is not None
        return item.thumb_status


def test_missing_thumbnails_are_made_when_the_store_is_opened(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    clip = stored(live_app, "wide.webm", "kho-clip.webm")
    photo = stored(live_app, "photo.jpg", "kho-anh.jpg")

    page = page_as("member")
    page.goto("/media")

    for media_id in (clip, photo):
        tile = page.locator(f'.mt[data-media-id="{media_id}"]')
        expect(tile).to_have_attribute("data-thumb-status", "ready", timeout=20_000)
        expect(tile.locator("img")).to_be_visible()
        assert status(live_app, media_id) == "ready"
    expect(page.locator(f'.mt[data-media-id="{clip}"] .mt-dur')).to_have_text("0:02")


def test_the_kind_filter_reloads_the_grid(page_as: Callable[..., Page], live_app: FastAPI) -> None:
    clip = stored(live_app, "clip.mp4", "loc-video.mp4")
    photo = stored(live_app, "photo.jpg", "loc-anh.jpg")

    page = page_as("member")
    page.goto("/media")
    page.get_by_text("Video", exact=True).click()

    expect(page).to_have_url(re.compile(r"/media\?kind=video(&|$)"))
    expect(page.locator(f'.mt[data-media-id="{clip}"]')).to_be_visible()
    expect(page.locator(f'.mt[data-media-id="{photo}"]')).to_have_count(0)
