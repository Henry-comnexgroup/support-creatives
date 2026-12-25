"""D36: "Dùng làm ảnh tham chiếu" on an image of a message puts it in the composer, no upload."""

import io
import uuid
from collections.abc import Callable

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, Request, expect

from app.modules.chat import service as chat_service
from app.modules.media import service as media_service
from tests.browser.conftest import PASSWORD
from tests.browser.test_chat_attach import last_message_files
from tests.browser.test_viewer import bmp
from tests.conftest import create_user

pytestmark = pytest.mark.browser


def test_an_incoming_image_becomes_the_reference_of_the_next_message(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user = create_user(live_app, roles=("member",), password=PASSWORD)
    with live_app.state.sessionmaker() as db:
        conversation_id = chat_service.create_conversation(db, user.id).id
        image = media_service.store_file(
            db,
            live_app.state.settings,
            io.BytesIO(bmp(40, 70)),
            f"muse-{uuid.uuid4().hex[:8]}.bmp",
            source="incoming",
        ).item.id
        chat_service.add_incoming(
            db, conversation_id, body="Ảnh Muse · 9:16", media_ids=[image], external_id="j-1-image"
        )
    page = page_as(user=user)
    uploads: list[Request] = []
    page.on("request", lambda r: uploads.append(r) if "/media/uploads" in r.url else None)
    page.goto(f"/chat/{conversation_id}")

    tile = page.locator(f'#chat-messages .msg.in .mt[data-media-id="{image}"]')
    tile.hover()
    reuse = tile.get_by_role("button", name="Dùng làm ảnh tham chiếu", exact=False)
    reuse.click()
    reuse.click()  # twice: still one file

    chips = page.locator('.composer-files .cf[data-state="done"]')
    expect(chips).to_have_count(1)
    expect(chips.first).to_have_attribute("data-media-id", str(image))
    page.locator("#composer textarea").fill("Video từ ảnh tham chiếu")
    page.get_by_role("button", name="Gửi").click()
    expect(page.locator("#chat-messages .msg.out")).to_have_count(1)
    assert last_message_files(live_app) == [image]
    assert uploads == []
