import base64
import os
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect
from sqlalchemy import func, select

from app.modules.chat.models import Message
from app.modules.media.models import MediaItem
from tests.browser.test_viewer import FIXTURES, bmp

pytestmark = pytest.mark.browser


def new_conversation(page_as: Callable[..., Page]) -> Page:
    page = page_as("member")
    page.goto("/chat")
    page.get_by_role("button", name="Bắt đầu hội thoại").click()
    expect(page.locator(".chat-title h1")).to_have_text("Hội thoại 1")
    return page


def images(tmp_path: Path, count: int, prefix: str = "anh") -> list[Path]:
    paths = []
    for n in range(count):
        path = tmp_path / f"{prefix}-{n}.bmp"
        path.write_bytes(bmp(40, 30))
        paths.append(path)
    return paths


def paste_image(page: Page, content: bytes) -> None:
    page.get_by_role("textbox", name="Nhắn tin").focus()
    page.evaluate(
        """(b64) => {
          const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
          const data = new DataTransfer();
          data.items.add(new File([bytes], "image.bmp", { type: "image/bmp" }));
          const options = { clipboardData: data, bubbles: true, cancelable: true };
          const event = new ClipboardEvent("paste", options);
          document.querySelector("textarea[name=body]").dispatchEvent(event);
        }""",
        base64.b64encode(content).decode(),
    )


def choose_in_modal(page: Page, paths: list[Path], hand_over: bool = True) -> None:
    """'+' opens the add-media modal (D29); its 'Chọn từ máy' takes the files."""
    page.get_by_role("button", name="Thêm ảnh, video").click()
    page.locator("dialog.mp [data-mp-input]").set_input_files([str(p) for p in paths])
    if hand_over:
        page.get_by_role("button", name="Đưa vào tin nhắn").click()
        expect(page.locator("dialog.mp")).to_be_hidden()


def last_message_files(app: FastAPI) -> list[int]:
    with app.state.sessionmaker() as db:
        message = db.scalars(select(Message).order_by(Message.id.desc())).first()
        assert message is not None
        return [link.media_id for link in message.media_links]


def test_choose_paste_and_send_four_files(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    page = new_conversation(page_as)
    clip = tmp_path / "video.webm"  # content of its own: the store keeps one row per content
    clip.write_bytes((FIXTURES / "clip.webm").read_bytes() + os.urandom(16))
    chosen = [*images(tmp_path, 2), clip]

    choose_in_modal(page, chosen)
    chips = page.locator(".composer-files .cf")
    expect(chips).to_have_count(3)
    paste_image(page, bmp(32, 32))
    expect(chips).to_have_count(4)
    expect(page.locator('.cf[data-state="done"]')).to_have_count(4, timeout=15_000)
    expect(page.locator(".cf").nth(2).locator(".cf-play")).to_be_visible()

    page.get_by_role("button", name="Gửi").click()

    expect(chips).to_have_count(0)
    expect(page.locator(".msg.out")).to_have_count(1)
    files = last_message_files(live_app)
    assert len(files) == 4
    with live_app.state.sessionmaker() as db:
        pasted = db.get(MediaItem, files[3])
        assert pasted is not None and pasted.source == "paste"


def test_a_pdf_is_refused_with_its_name(page_as: Callable[..., Page], tmp_path: Path) -> None:
    page = new_conversation(page_as)
    pdf = tmp_path / "checklist.pdf"
    pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 500)

    choose_in_modal(page, [pdf], hand_over=False)

    modal = page.locator("dialog.mp")
    expect(modal.locator(".mp-drop-note")).to_have_text("Chỉ nhận ảnh và video: checklist.pdf")
    expect(modal.locator("[data-mp-pinned] .mt")).to_have_count(0)
    expect(modal.get_by_role("button", name="Đưa vào tin nhắn")).to_be_disabled()
    modal.get_by_role("button", name="Hủy").click()
    expect(page.locator(".composer-files .cf")).to_have_count(0)


def test_eleven_files_keep_ten(page_as: Callable[..., Page], tmp_path: Path) -> None:
    page = new_conversation(page_as)

    choose_in_modal(page, images(tmp_path, 11), hand_over=False)

    expect(page.locator("dialog.mp .mp-note")).to_have_text("Mỗi tin tối đa 10 tệp")
    expect(page.locator("dialog.mp [data-mp-pinned] .mt")).to_have_count(10)
    page.get_by_role("button", name="Đưa vào tin nhắn").click()
    expect(page.locator(".composer-files .cf")).to_have_count(10)


def test_send_waits_for_uploads_and_a_removed_upload_is_cancelled(
    page_as: Callable[..., Page], live_app: FastAPI, tmp_path: Path
) -> None:
    page = new_conversation(page_as)
    slow = page.context.new_cdp_session(page)
    slow.send("Network.enable")
    slow.send(
        "Network.emulateNetworkConditions",
        {"offline": False, "latency": 0, "downloadThroughput": -1, "uploadThroughput": 64 * 1024},
    )
    big = tmp_path / "cham-lam.webm"
    big.write_bytes((FIXTURES / "clip.webm").read_bytes() + bytes(3 * 1024 * 1024))
    field = page.get_by_role("textbox", name="Nhắn tin")
    send = page.get_by_role("button", name="Gửi")

    field.fill("kèm video")
    choose_in_modal(page, [big])

    expect(page.locator('.cf[data-state="uploading"]')).to_have_count(1)
    expect(page.locator("[data-composer-wait]")).to_have_text("Đang tải 1 tệp…")
    expect(send).to_be_disabled()
    page.get_by_role("button", name="Bỏ tệp").click()

    expect(page.locator(".composer-files .cf")).to_have_count(0)
    expect(page.locator("[data-composer-wait]")).to_be_hidden()
    expect(send).to_be_enabled()
    with live_app.state.sessionmaker() as db:
        stored = db.scalar(
            select(func.count())
            .select_from(MediaItem)
            .where(MediaItem.original_name == "cham-lam.webm")
        )
    assert stored == 0
