"""D29: the "+" of the composer opens one modal: the upload area on top, the media store below."""

import io
import re
import uuid
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from playwright.sync_api import Locator, Page, Request, expect

from app.modules.chat.service import create_conversation
from app.modules.media import service
from tests.browser.conftest import PASSWORD
from tests.browser.test_chat_attach import last_message_files
from tests.browser.test_viewer import bmp
from tests.conftest import create_user

pytestmark = pytest.mark.browser


def store_images(app: FastAPI, tag: str, count: int, type_name: str | None = None) -> list[int]:
    """`count` images named <tag>-<n>.bmp, oldest first; typed if asked."""
    ids = []
    with app.state.sessionmaker() as db:
        type_id = service.create_type(db, type_name, None).id if type_name else None
        for n in range(count):
            item = service.store_file(
                db, app.state.settings, io.BytesIO(bmp(20, 20)), f"{tag}-{n}.bmp", "demo"
            ).item
            if type_id is not None:
                service.set_item_type(db, item, type_id)
            ids.append(item.id)
    return ids


def chat_page(page_as: Callable[..., Page], live_app: FastAPI) -> Page:
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        conversation_id = create_conversation(db, user.id).id
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    return page


def open_modal(page: Page, search: str = "") -> None:
    page.get_by_role("button", name="Thêm ảnh, video").click()
    modal = page.locator("dialog.mp")
    expect(modal).to_be_visible()
    if search:
        modal.get_by_role("searchbox").fill(search)
        expect(modal.locator("[data-mp-grid]")).to_have_attribute("data-q", search)


def tile(page: Page, media_id: int) -> Locator:
    return page.locator(f'dialog.mp .mt[data-media-id="{media_id}"] .mt-pick')


def test_the_plus_opens_the_modal_not_the_file_chooser(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    page = chat_page(page_as, live_app)
    choosers: list[object] = []
    page.on("filechooser", lambda chooser: choosers.append(chooser))

    open_modal(page)

    modal = page.locator("dialog.mp")
    expect(modal.get_by_role("heading", name="Thêm ảnh, video")).to_be_visible()
    expect(modal.get_by_text("Kéo thả ảnh, video vào đây hoặc dán (Ctrl+V)")).to_be_visible()
    expect(modal.get_by_role("button", name="Chọn từ máy")).to_be_visible()
    expect(modal.locator(".mp-store")).to_be_visible()
    expect(modal.get_by_role("button", name="Đưa vào tin nhắn")).to_be_disabled()
    assert choosers == []


def test_pick_two_from_the_store_without_uploading_again_then_send(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    first, second, third = store_images(live_app, tag, 3)
    page = chat_page(page_as, live_app)
    uploads: list[Request] = []
    page.on("request", lambda r: uploads.append(r) if r.url.endswith("/media/uploads") else None)

    open_modal(page, tag)
    tile(page, third).click()
    tile(page, first).click()
    expect(page.locator("dialog.mp [data-mp-count]")).to_have_text("Đã chọn 2")
    expect(page.locator(f'dialog.mp .mt[data-media-id="{third}"]')).to_have_attribute(
        "data-order", "1"
    )
    page.get_by_role("button", name="Đưa vào tin nhắn").click()

    expect(page.locator("dialog.mp")).to_be_hidden()
    chips = page.locator('.composer-files .cf[data-state="done"]')
    expect(chips).to_have_count(2)
    expect(chips.nth(0)).to_have_attribute("data-media-id", str(third))
    expect(chips.nth(1)).to_have_attribute("data-media-id", str(first))
    page.get_by_role("button", name="Gửi").click()
    expect(page.locator("#chat-messages .msg")).to_have_count(1)
    assert last_message_files(live_app) == [third, first]
    assert uploads == []
    assert second not in last_message_files(live_app)


def test_filters_by_kind_type_and_name_and_loads_more_on_scroll(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    ids = store_images(live_app, tag, 61)
    typed = store_images(live_app, f"{tag}x", 1, type_name=f"Loại {tag}")
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page, f"{tag}-")
    tiles = modal.locator(".mp-grid .mt")
    expect(tiles).to_have_count(60)
    tiles.last.scroll_into_view_if_needed()
    expect(tiles).to_have_count(61)
    expect(modal.locator(f'.mt[data-media-id="{ids[0]}"] .mt-cap')).to_have_text(f"{tag}-0.bmp")

    modal.get_by_role("searchbox").fill(tag)
    modal.get_by_label("Loại", exact=True).select_option(label=f"Loại {tag}")
    expect(tiles).to_have_count(1)
    expect(modal.locator(f'.mt[data-media-id="{typed[0]}"] .mt-type')).to_have_text(f"Loại {tag}")

    modal.get_by_text("Video", exact=True).click()
    expect(modal.locator(".mp-empty")).to_have_text("Không có tệp nào khớp.")


def test_ten_files_at_most_and_files_already_in_the_message_are_marked(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    ids = store_images(live_app, tag, 11)
    page = chat_page(page_as, live_app)

    open_modal(page, tag)
    for media_id in ids[:9]:
        tile(page, media_id).click()
    page.get_by_role("button", name="Đưa vào tin nhắn").click()
    expect(page.locator(".composer-files .cf")).to_have_count(9)

    open_modal(page, tag)
    modal = page.locator("dialog.mp")
    expect(modal.locator(f'.mt[data-media-id="{ids[0]}"] .mt-inmsg')).to_have_text(
        "Đã có trong tin"
    )
    expect(tile(page, ids[0])).to_be_disabled()
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 0")
    tile(page, ids[9]).click()
    tile(page, ids[10]).click()
    expect(modal.locator(".mp-note")).to_have_text("Mỗi tin tối đa 10 tệp")
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 1")
    page.get_by_role("button", name="Đưa vào tin nhắn").click()

    expect(page.locator(".composer-files .cf")).to_have_count(10)


def test_cancel_and_escape_leave_the_message_alone_and_the_filters_stay(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:8]
    (only,) = store_images(live_app, tag, 1)
    page = chat_page(page_as, live_app)
    modal = page.locator("dialog.mp")

    open_modal(page, tag)
    tile(page, only).click()
    modal.get_by_role("button", name="Hủy").click()
    expect(modal).to_be_hidden()
    expect(page.locator(".composer-files .cf")).to_have_count(0)

    open_modal(page)
    expect(modal.get_by_role("searchbox")).to_have_value(tag)
    expect(modal.locator("[data-mp-count]")).to_have_text("Đã chọn 0")
    tile(page, only).click()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    expect(page.locator(".composer-files .cf")).to_have_count(0)
    assert re.search(r"/chat/\d+$", page.url)
