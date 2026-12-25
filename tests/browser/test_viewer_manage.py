"""D30-D31 in the viewer: rename a file in place, give it a type, add a type on the spot."""

import io
import uuid
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect

from app.modules.chat.service import create_conversation, send_message
from app.modules.identity.models import Permission, Role
from app.modules.media import service
from app.modules.media.models import MediaItem
from tests.browser.conftest import PASSWORD
from tests.browser.test_viewer import bmp
from tests.conftest import create_user

pytestmark = pytest.mark.browser


def stored(app: FastAPI, name: str) -> int:
    with app.state.sessionmaker() as db:
        return service.store_file(db, app.state.settings, io.BytesIO(bmp()), name, "demo").item.id


def item(app: FastAPI, media_id: int) -> MediaItem:
    with app.state.sessionmaker() as db:
        found = db.get(MediaItem, media_id)
        assert found is not None
        return found


def open_in_store(page: Page, media_id: int, query: str) -> None:
    page.goto(f"/media?q={query}")
    page.locator(f'.mt[data-media-id="{media_id}"] .mt-open').click()
    expect(page.locator("dialog.mv")).to_be_visible()


def test_rename_in_the_store_viewer_keeps_the_extension_and_updates_the_tile(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:6]
    media_id = stored(live_app, f"IMG_{tag}.bmp")
    page = page_as("member")
    open_in_store(page, media_id, tag)
    viewer = page.locator("dialog.mv")
    field = viewer.get_by_label("Tên tệp", exact=True)

    viewer.get_by_role("button", name="Đổi tên tệp").click()
    expect(field).to_have_value(f"IMG_{tag}")
    expect(viewer.locator(".mv-ext")).to_have_text(".bmp")
    field.fill("   ")
    field.press("Enter")
    expect(viewer.locator(".mv-rename-err")).to_have_text("Tên tệp không được trống")
    expect(field).to_be_focused()

    field.fill(f"Áo beige {tag}")
    field.press("Enter")

    expect(viewer.locator(".mv-name")).to_have_text(f"Áo beige {tag}.bmp")
    expect(viewer.locator(".mv-note")).to_have_text("Đã đổi tên tệp")
    expect(viewer.locator(".mv-meta")).to_contain_text(f"Tên lúc tải lên: IMG_{tag}.bmp")
    expect(viewer.locator(".mv-dl")).to_have_attribute("href", f"/media/{media_id}/download")
    expect(page.locator(f'.mt[data-media-id="{media_id}"] .mt-cap')).to_have_text(
        f"Áo beige {tag}.bmp"
    )
    assert item(live_app, media_id).name == f"Áo beige {tag}.bmp"


def test_escape_cancels_the_rename_without_closing_the_viewer(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:6]
    media_id = stored(live_app, f"esc-{tag}.bmp")
    page = page_as("member")
    open_in_store(page, media_id, tag)
    viewer = page.locator("dialog.mv")

    viewer.locator(".mv-name").click()
    viewer.get_by_label("Tên tệp", exact=True).fill("không lưu")
    page.keyboard.press("Escape")

    expect(viewer).to_be_visible()
    expect(viewer.locator(".mv-name")).to_have_text(f"esc-{tag}.bmp")
    expect(viewer.get_by_label("Tên tệp", exact=True)).to_be_hidden()


def test_a_type_is_given_in_the_store_viewer_and_a_new_one_made_on_the_spot(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:6]
    media_id = stored(live_app, f"loai-{tag}.bmp")
    with live_app.state.sessionmaker() as db:
        service.create_type(db, f"Có sẵn {tag}", None)
    page = page_as("member")
    open_in_store(page, media_id, tag)
    viewer = page.locator("dialog.mv")
    choice = viewer.get_by_label("Loại", exact=True)

    choice.select_option(label=f"Có sẵn {tag}")
    expect(viewer.locator(".mv-note")).to_have_text(f"Đã gắn loại “Có sẵn {tag}”")
    expect(page.locator(f'.mt[data-media-id="{media_id}"] .mt-type')).to_have_text(f"Có sẵn {tag}")

    choice.select_option(label="+ Loại mới…")
    fresh = viewer.get_by_label("Tên loại mới")
    fresh.fill(f"Mới {tag}")
    fresh.press("Enter")

    expect(viewer.locator(".mv-note")).to_have_text(f"Đã gắn loại “Mới {tag}”")
    expect(choice).to_have_value(str(item(live_app, media_id).type_id))
    assert item(live_app, media_id).type is not None

    choice.select_option(label="Chưa phân loại")
    expect(viewer.locator(".mv-note")).to_have_text("Đã bỏ loại")
    expect(page.locator(f'.mt[data-media-id="{media_id}"] .mt-type')).to_have_count(0)


def test_the_chat_viewer_renames_and_types_too(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:6]
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    media_id = stored(live_app, f"chat-{tag}.bmp")
    with live_app.state.sessionmaker() as db:
        conversation = create_conversation(db, user.id)
        send_message(db, user.id, conversation.id, "ảnh", [media_id])
        service.create_type(db, f"Chat {tag}", None)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation.id}")
    page.locator(f'#chat-messages .mt[data-media-id="{media_id}"] .mt-open').click()
    viewer = page.locator("dialog.mv")

    viewer.get_by_role("button", name="Đổi tên tệp").click()
    viewer.get_by_label("Tên tệp", exact=True).fill(f"đổi trong chat {tag}")
    viewer.get_by_label("Tên tệp", exact=True).press("Enter")
    expect(viewer.locator(".mv-name")).to_have_text(f"đổi trong chat {tag}.bmp")
    viewer.get_by_label("Loại", exact=True).select_option(label=f"Chat {tag}")
    expect(viewer.locator(".mv-note")).to_have_text(f"Đã gắn loại “Chat {tag}”")
    expect(viewer.get_by_role("button", name="Đưa vào tin nhắn")).to_be_visible()

    found = item(live_app, media_id)
    assert found.name == f"đổi trong chat {tag}.bmp" and found.type is not None


def test_without_media_manage_the_viewer_only_shows_name_and_type(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    tag = uuid.uuid4().hex[:6]
    media_id = stored(live_app, f"xem-{tag}.bmp")
    with live_app.state.sessionmaker() as db:
        db.add(
            Role(
                key=f"xem_{tag}",
                name=f"Chỉ xem {tag}",
                permissions=[db.get(Permission, "media.view")],
            )
        )
        db.commit()
    page = page_as(f"xem_{tag}")
    open_in_store(page, media_id, tag)
    viewer = page.locator("dialog.mv")

    expect(viewer.locator(".mv-name")).to_have_text(f"xem-{tag}.bmp")
    expect(viewer.get_by_role("button", name="Đổi tên tệp")).to_have_count(0)
    expect(viewer.get_by_label("Loại", exact=True)).to_have_count(0)
    expect(viewer.locator(".mv-type-text")).to_have_text("Chưa phân loại")
