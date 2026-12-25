"""SPEC-muse-bridge on the bench: the Gmail picker in the chat header (D32).

Runs as the bench admin. No real video is made here (it spends a Gmail's Muse quota): the real send
is checked by hand at B10 (tasks/muse-video-todo.md). Needs SC_TOOL_MUSE_TOKEN set on the bench.
Conversations are named e2e-<tag> and deleted at the end (D28).
"""

from playwright.sync_api import Page, expect

from e2e.test_chat import delete_open_conversation, new_conversation, tag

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

    page.locator("#composer textarea").fill("chỉ lưu, không gửi Muse")
    page.locator("#composer textarea").press("Enter")
    last = page.locator("#chat-messages .msg.out").last
    expect(last).to_have_attribute("data-status", "saved", timeout=SLOW)
    expect(last.locator(".msg-err")).to_have_count(0)

    delete_open_conversation(page)
