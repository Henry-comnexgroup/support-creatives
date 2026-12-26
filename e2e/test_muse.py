"""SPEC-muse-bridge on the bench: the Gmail picker in the chat header (D32).

Runs as the bench admin. No real video is made here (it spends a Gmail's Muse quota): the real send
is checked by hand at B10 (tasks/muse-video-todo.md). Needs SC_TOOL_MUSE_TOKEN set on the bench.
Conversations are named e2e-<tag> and deleted at the end (D28).
"""

import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from e2e.test_chat import choose_in_modal, delete_open_conversation, new_conversation, own_copy, tag

SLOW = 20_000


def test_the_picker_lists_gmails_and_an_unbound_conversation_only_saves(
    page: Page, base_url: str
) -> None:
    new_conversation(page, base_url, f"e2e-{tag()} muse")

    picker = page.locator("#muse-tool .muse-picker")
    expect(picker).to_be_visible(timeout=SLOW)
    gmail = picker.get_by_label("Gmail Muse")
    expect(gmail.locator("option").first).to_have_text("Không gửi Muse")
    expect(picker.get_by_label("Khung video")).to_have_value("9:16")
    for text in gmail.locator("option[disabled]").all_inner_texts():
        assert " — " in text, text  # a Gmail that cannot be used says why

    page.locator("#composer textarea").fill("chỉ lưu, không gửi Muse")
    page.locator("#composer textarea").press("Enter")
    last = page.locator("#chat-messages .msg.out").last
    expect(last).to_have_attribute("data-status", "saved", timeout=SLOW)
    expect(last.locator(".msg-err")).to_have_count(0)

    delete_open_conversation(page)


def test_the_kind_is_kept_per_conversation(page: Page, base_url: str) -> None:
    """D36: the picker's Loại (Video / Ảnh) is stored with the conversation."""
    new_conversation(page, base_url, f"e2e-{tag()} muse loại")
    kind = page.locator("#muse-tool .muse-picker").get_by_label("Loại Muse")
    expect(kind).to_have_value("video", timeout=SLOW)

    kind.select_option("image")
    expect(page.locator("#muse-tool .muse-picker").get_by_label("Loại Muse")).to_have_value("image")
    page.reload()
    expect(page.locator("#muse-tool .muse-picker").get_by_label("Loại Muse")).to_have_value(
        "image", timeout=SLOW
    )

    delete_open_conversation(page)


MUSE_GMAIL = os.environ.get("SC_E2E_MUSE_GMAIL", "")
# tool-muse waits up to ~20 min and retries a Muse server error in the thread
REAL_TIMEOUT = 35 * 60_000
PROMPT = (
    "Generate one vertical 9:16 video, 10 seconds, an ordinary home video. Use Image 1 as the "
    "first frame; Image 2 is a product reference only. The person smiles and waves. No text."
)


@pytest.mark.skipif(
    not MUSE_GMAIL, reason="real Muse send: set SC_E2E_MUSE_GMAIL (spends that Gmail's video quota)"
)
def test_a_real_send_ends_with_a_video_or_a_shown_error(
    page: Page, base_url: str, tmp_path: Path
) -> None:
    """B10 on the bench: pick SC_E2E_MUSE_GMAIL, send a prompt and two images, wait for the outcome.

    Either the video comes back as an incoming message, or the message shows why it failed (cookie
    expired, quota with its date, or tool-muse's words). The conversation stays for a person to see.
    """
    new_conversation(page, base_url, f"e2e-{tag()} muse thật")
    picker = page.locator("#muse-tool .muse-picker")
    expect(picker).to_be_visible(timeout=SLOW)
    option = picker.get_by_label("Gmail Muse").locator("option", has_text=MUSE_GMAIL)
    picker.get_by_label("Gmail Muse").select_option(option.get_attribute("value"))
    expect(page.locator("#muse-tool .muse-picker").get_by_label("Gmail Muse")).to_have_value(
        option.get_attribute("value")
    )

    choose_in_modal(
        page,
        [own_copy(tmp_path, "photo.jpg", "nguoi.jpg"), own_copy(tmp_path, "bars.png", "ao.png")],
    )
    # the composer does not send while a file is still uploading
    expect(page.locator('.cf[data-state="done"]')).to_have_count(2, timeout=SLOW)
    page.locator("#composer textarea").fill(PROMPT)
    page.get_by_role("button", name="Gửi").click()

    sent = page.locator("#chat-messages .msg.out").last
    expect(sent).to_have_attribute("data-status", re.compile("sending|failed"), timeout=SLOW)
    outcome = page.locator("#chat-messages .msg.in video, #chat-messages .msg.in .media-thumb").or_(
        sent.locator(".msg-err")
    )
    expect(outcome.first).to_be_visible(timeout=REAL_TIMEOUT)
    if sent.get_attribute("data-status") == "failed":
        error = sent.locator(".msg-err").inner_text()
        print("Muse send failed with:", error)
        assert error.startswith("Gửi lỗi: ")
    else:
        expect(sent).to_have_attribute("data-status", "sent")
