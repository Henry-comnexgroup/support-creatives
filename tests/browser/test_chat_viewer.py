import io
import os
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, Request, expect
from sqlalchemy import select

from app.modules.chat.models import Message, MessageMedia
from app.modules.chat.service import create_conversation, send_message
from app.modules.media.service import store_file
from tests.browser.conftest import PASSWORD
from tests.browser.test_viewer import FIXTURES, bmp
from tests.conftest import create_user

pytestmark = pytest.mark.browser


def stored(app: FastAPI, content: bytes, name: str) -> int:
    with app.state.sessionmaker() as db:
        return store_file(db, app.state.settings, io.BytesIO(content), name, source="demo").item.id


def setup_conversation(app: FastAPI) -> tuple[object, int, list[int], int]:
    """Two images sent, a video received, then one more image sent."""
    user = create_user(app, roles=("member",), password=PASSWORD)
    first, second, last = (stored(app, bmp(60, 40), f"cv-anh-{n}.bmp") for n in range(3))
    clip = stored(app, (FIXTURES / "short.webm").read_bytes() + os.urandom(16), "cv-ban-sua.webm")
    with app.state.sessionmaker() as db:
        conversation = create_conversation(db, user.id)
        send_message(db, user.id, conversation.id, "hai ảnh đầu", [first, second])
        reply = Message(conversation_id=conversation.id, direction="in", body="Sửa xong rồi nhé")
        reply.media_links = [MessageMedia(position=0, media_id=clip)]
        db.add(reply)
        db.commit()
        send_message(db, user.id, conversation.id, "", [last])
        return user, conversation.id, [first, second, clip, last], clip


def test_the_viewer_walks_the_conversation_from_the_file_clicked(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, conversation_id, files, _ = setup_conversation(live_app)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    viewer = page.locator("dialog.mv")

    page.locator(f'#chat-messages .mt[data-media-id="{files[1]}"] .mt-open').click()

    expect(viewer.locator(".mv-count")).to_have_text("2 / 4")
    expect(viewer.locator(".mv-name")).to_have_text("cv-anh-1.bmp")
    page.keyboard.press("ArrowRight")
    expect(viewer.locator(".mv-name")).to_have_text("cv-ban-sua.webm")
    page.keyboard.press("ArrowRight")
    expect(viewer.locator(".mv-count")).to_have_text("4 / 4")
    expect(viewer.get_by_role("button", name="Đưa vào tin nhắn")).to_be_visible()


def test_hovering_a_file_offers_its_download(
    page_as: Callable[..., Page], live_app: FastAPI
) -> None:
    user, conversation_id, files, _ = setup_conversation(live_app)
    page = page_as(user=user)
    page.goto(f"/chat/{conversation_id}")
    tile = page.locator(f'#chat-messages .mt[data-media-id="{files[0]}"]')

    tile.hover()
    with page.expect_download() as info:
        tile.locator(".mt-dl").click()

    assert info.value.suggested_filename == "cv-anh-0.bmp"


def test_attach_from_the_viewer_sends_the_same_file_without_uploading(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    user, conversation_id, _, clip = setup_conversation(live_app)
    page = page_as(user=user)
    uploads: list[Request] = []
    page.on("request", lambda r: uploads.append(r) if "/media/uploads" in r.url else None)
    page.goto(f"/chat/{conversation_id}")

    page.locator(f'#chat-messages .mt[data-media-id="{clip}"] .mt-open').click()
    page.locator("dialog.mv").get_by_role("button", name="Đưa vào tin nhắn").click()

    expect(page.locator("dialog.mv")).to_be_hidden()
    chip = page.locator(f'.composer-files .cf[data-media-id="{clip}"]')
    expect(chip).to_have_attribute("data-state", "done")
    expect(page.get_by_role("textbox", name="Nhắn tin")).to_be_focused()
    page.get_by_role("textbox", name="Nhắn tin").fill("Sau lưng chữ V khoét sâu, xem lại")
    page.keyboard.press("Enter")

    expect(page.locator(".msg.out").last.locator(f'.mt[data-media-id="{clip}"]')).to_be_visible()
    assert uploads == []
    with live_app.state.sessionmaker() as db:
        message = db.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.id.desc())
        ).first()
        assert message is not None
        assert message.body == "Sau lưng chữ V khoét sâu, xem lại"
        assert [link.media_id for link in message.media_links] == [clip]
