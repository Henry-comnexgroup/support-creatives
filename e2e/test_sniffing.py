"""SPEC-sniffing in a real browser against the bench.

The bench opens a real Camoucat browser for a profile without a proxy (it goes out through the
machine's IP) and records a session. The e2e cannot steer that browser to a page, so traffic is
covered by the Linux tests; here the whole flow is walked: start, stop, list, download, delete.
Every test closes the browser and removes the profile it created.
"""

import json
from pathlib import Path

from playwright.sync_api import Page, expect

from e2e.test_profiles import SLOW, clean_up, confirm, open_profiles, row, tag


def add_profile(page: Page, base_url: str, name: str) -> None:
    open_profiles(page, base_url)
    page.click("#add-profile")
    page.fill("#panel #f-name", name)
    page.locator("#panel").get_by_role("button", name="Thêm profile").click()
    expect(page.locator("#panel")).to_be_hidden(timeout=SLOW)


def close_browser_if_running(page: Page, base_url: str, name: str) -> None:
    open_profiles(page, base_url, name)
    close = row(page, name).get_by_role("button", name=f"Tắt trình duyệt {name}")
    if close.count():
        close.click()
        if page.locator("#confirm-dialog").is_visible():
            confirm(page)
        expect(row(page, name).locator("[data-browser-state='idle']")).to_be_visible(timeout=SLOW)


def test_record_stop_download_and_delete_a_session(page: Page, base_url: str) -> None:
    t = tag()
    name = f"e2e-{t}"
    try:
        add_profile(page, base_url, name)
        profile_row = row(page, name)
        expect(profile_row.get_by_role("button", name=f"Bắt đầu Sniff {name}")).to_have_count(0)

        profile_row.get_by_role("button", name=f"Mở trình duyệt {name}").click()
        expect(profile_row.locator("[data-browser-state='running']")).to_be_visible(timeout=SLOW)
        cell = profile_row.locator("[id^='sniff-cell-']")
        expect(profile_row.get_by_role("button", name=f"Bắt đầu Sniff {name}")).to_be_visible()

        profile_row.get_by_role("button", name=f"Bắt đầu Sniff {name}").click()
        expect(cell).to_contain_text("Đang ghi")
        expect(page.locator("#sniff-count")).to_contain_text("1 đang sniff")
        expect(profile_row.get_by_role("button", name=f"Bắt đầu Sniff {name}")).to_have_count(0)

        profile_row.get_by_role("button", name=f"Dừng Sniff {name}").click()
        expect(cell).to_contain_text("Đã lưu")
        expect(cell).to_contain_text(".jsonl")

        profile_row.get_by_role("button", name=f"Các lần sniff của {name}").click()
        files = page.locator("#panel tr[data-sniff-file]")
        expect(files).to_have_count(1)
        expect(files.first).to_contain_text("Dừng tay")
        with page.expect_download() as download:
            files.first.get_by_role("link", name="Tải").click()
        text = Path(download.value.path()).read_text(encoding="utf-8")
        lines = [json.loads(x) for x in text.splitlines()]
        assert lines[0]["type"] == "meta" and lines[0]["profile_name"] == name
        assert lines[-1]["type"] == "end" and lines[-1]["reason"] == "user"

        files.first.get_by_role("button", name="Xóa").click()
        confirm(page)
        expect(page.locator("#panel")).to_contain_text("Chưa có file nào")
        page.keyboard.press("Escape")

        # a second recording, then closing the browser: asks first, and the file is kept
        profile_row.get_by_role("button", name=f"Bắt đầu Sniff {name}").click()
        expect(cell).to_contain_text("Đang ghi")
        profile_row.get_by_role("button", name=f"Tắt trình duyệt {name}").click()
        expect(page.locator("#confirm-message")).to_contain_text("dừng và lưu file")
        confirm(page)
        expect(profile_row.locator("[data-browser-state='idle']")).to_be_visible(timeout=SLOW)
        expect(cell).to_contain_text("Đã lưu")

        profile_row.get_by_role("button", name=f"Các lần sniff của {name}").click()
        expect(page.locator("#panel tr[data-sniff-file]")).to_have_count(1)
        expect(page.locator("#panel tr[data-sniff-file]")).to_contain_text("Trình duyệt đóng")
        page.get_by_role("button", name="Xóa tất cả").click()
        confirm(page)
        expect(page.locator("#panel")).to_contain_text("Chưa có file nào")
        page.keyboard.press("Escape")
    finally:
        close_browser_if_running(page, base_url, name)
        clean_up(page, base_url, t)
