"""D30-D31 on /media in the browser: the types panel, the Loại filter, chips and names."""

import io
import os
import re
import uuid
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.media import service

pytestmark = pytest.mark.browser
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "media"


def stored(app: FastAPI, name: str, type_name: str | None = None) -> int:
    """A photo of its own (the store keeps one row per content), typed if asked."""
    content = (FIXTURES / "photo.jpg").read_bytes() + os.urandom(16)
    with app.state.sessionmaker() as db:
        item = service.store_file(db, app.state.settings, io.BytesIO(content), name, "demo").item
        if type_name is not None:
            service.set_item_type(db, item, service.create_type(db, type_name, None).id)
        return item.id


def test_the_types_panel_adds_renames_and_deletes_and_the_filter_follows(
    page_as: Callable[..., Page],
) -> None:
    tag = uuid.uuid4().hex[:6]
    page = page_as("member")
    page.goto("/media")
    panel = page.locator("#panel")
    options = page.locator('select[name="type"] option')

    page.locator("#media-types").click()
    expect(panel).to_be_visible()
    field = panel.get_by_label("Thêm loại")
    field.fill(f"Mẫu {tag}")
    field.press("Enter")

    row = panel.get_by_label(f"Tên loại Mẫu {tag}")
    expect(row).to_be_visible()
    expect(options.filter(has_text=f"Mẫu {tag}")).to_have_count(1)

    row.fill(f"Áo {tag}")
    row.press("Enter")

    expect(panel.get_by_label(f"Tên loại Áo {tag}")).to_be_visible()
    expect(options.filter(has_text=f"Áo {tag}")).to_have_count(1)
    expect(options.filter(has_text=f"Mẫu {tag}")).to_have_count(0)

    panel.get_by_role("button", name=f"Xóa loại Áo {tag}").click()
    expect(page.locator("#confirm-message")).to_contain_text(f"Xóa loại “Áo {tag}”?")
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()

    expect(panel.get_by_label(f"Tên loại Áo {tag}")).to_have_count(0)
    expect(options.filter(has_text=f"Áo {tag}")).to_have_count(0)


def test_the_type_filter_shows_that_type_with_its_chip_and_names_under_tiles(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:6]
    typed = stored(live_app, f"logo-{tag}.jpg", f"Logo {tag}")
    plain = stored(live_app, f"tron-{tag}.jpg")
    page = page_as("member")
    page.goto("/media")

    caption = page.locator(f'.mt[data-media-id="{plain}"] .mt-cap')
    expect(caption).to_be_visible()  # the name shows without hovering
    expect(caption).to_have_text(f"tron-{tag}.jpg")

    page.locator('select[name="type"]').select_option(label=f"Logo {tag}")

    expect(page).to_have_url(re.compile(r"/media\?.*type=\d+"))
    tile = page.locator(f'.mt[data-media-id="{typed}"]')
    expect(tile.locator(".mt-type")).to_have_text(f"Logo {tag}")
    expect(page.locator(f'.mt[data-media-id="{plain}"]')).to_have_count(0)
