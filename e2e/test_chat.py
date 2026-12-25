"""SPEC-chat and SPEC-media success criteria in a real browser against the bench.

Runs as the bench admin. Conversations are named e2e-<tag>; v1 has no way to delete a conversation
or a stored file (SPEC-chat/SPEC-media, out of scope), so they stay on the bench, findable by name.
Uploaded files get a few random bytes so each run stores new content (the store keeps one row per
content). Videos are WebM: Playwright's Chromium cannot play H.264.
"""

import base64
import os
import re
import uuid
from pathlib import Path

from playwright.sync_api import Page, expect

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "media"
SLOW = 20_000


def tag() -> str:
    return uuid.uuid4().hex[:8]


def own_copy(tmp_path: Path, fixture: str, name: str) -> Path:
    """The fixture with random bytes appended: content no earlier run stored."""
    path = tmp_path / name
    path.write_bytes((FIXTURES / fixture).read_bytes() + os.urandom(16))
    return path


def new_conversation(page: Page, base_url: str, title: str) -> int:
    page.goto(f"{base_url}/chat")
    page.locator("form[action='/chat'] button").first.click()
    expect(page.locator(".chat-title h1")).to_have_text(re.compile(r"^Hội thoại \d+$"))
    page.locator(".chat-title h1").click()
    field = page.locator(".chat-rename input")
    field.fill(title)
    field.press("Enter")
    expect(page.locator(".chat-title h1")).to_have_text(title)
    return int(page.url.rstrip("/").split("/")[-1])


def test_conversations_have_unique_titles_and_keep_their_messages(
    page: Page, base_url: str
) -> None:
    t = tag()
    first = new_conversation(page, base_url, f"e2e-{t} đơn áo")
    new_conversation(page, base_url, f"e2e-{t} khác")

    page.locator(".chat-title h1").click()
    field = page.locator(".chat-rename input")
    field.fill(f"  E2E-{t} ĐƠN ÁO ")
    field.press("Enter")
    expect(page.locator(".chat-rename .err")).to_have_text("Bạn đã có hội thoại tên này")
    field.press("Escape")

    page.goto(f"{base_url}/chat/{first}")
    box = page.get_by_role("textbox", name="Nhắn tin")
    box.fill("hello muse")
    box.press("Enter")
    expect(page.locator(".msg.out .bubble").last).to_have_text("hello muse")
    page.reload()
    expect(page.locator(".msg.out .bubble").last).to_have_text("hello muse")
    expect(page.locator(".chat-item.on .chat-item-prev")).to_have_text("hello muse")


def test_attach_paste_send_view_download_and_attach_again(
    page: Page, base_url: str, tmp_path: Path
) -> None:
    t = tag()
    new_conversation(page, base_url, f"e2e-{t} ảnh video")
    image = own_copy(tmp_path, "photo.jpg", f"e2e-{t}-anh.jpg")
    video = own_copy(tmp_path, "clip.webm", f"e2e-{t}-video.webm")
    pdf = tmp_path / f"e2e-{t}.pdf"
    pdf.write_bytes(b"%PDF-1.7\n" + b"x" * 400)
    chips = page.locator(".composer-files .cf")

    page.locator("[data-composer-input]").set_input_files(str(pdf))
    expect(page.locator(".composer-note")).to_have_text(f"Chỉ nhận ảnh và video: e2e-{t}.pdf")
    page.locator("[data-composer-input]").set_input_files([str(image), str(video)])
    page.get_by_role("textbox", name="Nhắn tin").focus()
    page.evaluate(
        """(b64) => {
          const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
          const data = new DataTransfer();
          data.items.add(new File([bytes], "image.png", { type: "image/png" }));
          const options = { clipboardData: data, bubbles: true, cancelable: true };
          const box = document.querySelector("textarea[name=body]");
          box.dispatchEvent(new ClipboardEvent("paste", options));
        }""",
        base64.b64encode((FIXTURES / "bars.png").read_bytes() + os.urandom(16)).decode(),
    )
    expect(chips).to_have_count(3)
    expect(page.locator('.cf[data-state="done"]')).to_have_count(3, timeout=SLOW)
    page.get_by_role("textbox", name="Nhắn tin").fill("xem lại lưng chữ V")
    page.get_by_role("button", name="Gửi").click()

    sent = page.locator(".msg.out").last
    expect(sent.locator(".msg-files.grid2 .mt")).to_have_count(3)
    expect(sent.locator(".mt.video .mt-dur")).to_have_text("0:03")

    sent.locator(".mt").first.hover()
    with page.expect_download() as info:
        sent.locator(".mt").first.locator(".mt-dl").click()
    assert info.value.suggested_filename == f"e2e-{t}-anh.jpg"

    sent.locator(".mt.video .mt-open").click()
    viewer = page.locator("dialog.mv")
    expect(viewer.locator(".mv-name")).to_have_text(f"e2e-{t}-video.webm")
    expect(viewer.locator(".mv-view video")).to_be_visible()
    page.keyboard.press("ArrowLeft")
    expect(viewer.locator(".mv-name")).to_have_text(f"e2e-{t}-anh.jpg")
    page.keyboard.press("ArrowRight")
    viewer.get_by_role("button", name="Đưa vào tin nhắn").click()
    expect(viewer).to_be_hidden()
    expect(chips).to_have_count(1)
    page.get_by_role("textbox", name="Nhắn tin").fill("sửa đoạn cuối")
    page.keyboard.press("Enter")
    expect(page.locator(".msg.out").last.locator(".mt.video")).to_have_count(1)

    page.goto(f"{base_url}/media?q=e2e-{t}")
    expect(page.locator(".media-grid .mt")).to_have_count(2)  # the pasted one is named anh-dan-...
    page.get_by_text("Video", exact=True).click()
    expect(page.locator(".media-grid .mt")).to_have_count(1)
    page.locator(".media-grid .mt .mt-open").click()
    expect(page.locator("dialog.mv .mv-name")).to_have_text(f"e2e-{t}-video.webm")
