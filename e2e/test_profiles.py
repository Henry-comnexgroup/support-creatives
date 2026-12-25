"""SPEC-profiles success criteria in a real browser against the bench.

The bench makes real Camoucat fingerprints; proxies and Gmail accounts are made-up
(e2e-<tag>.example.com, e2e-<tag>-a@example.com) and never contacted. Every test removes what it
created, profiles first because a profile holds on to its proxy and Gmail accounts.
"""

import re
import uuid

from playwright.sync_api import Page, expect

from e2e.test_gmail import add_account, open_gmail
from e2e.test_gmail import delete_rows_matching as delete_gmail
from e2e.test_proxies import add_proxy, open_proxies
from e2e.test_proxies import delete_rows_matching as delete_proxies

SLOW = 90_000  # the first fingerprint of a bench process loads the model


def tag() -> str:
    return uuid.uuid4().hex[:8]


def open_profiles(page: Page, base_url: str, query: str = "") -> None:
    page.goto(f"{base_url}/profiles" + (f"?q={query}" if query else ""))
    expect(page.locator("#profiles-table")).to_be_visible()


def row(page: Page, name: str):  # type: ignore[no-untyped-def]
    return page.locator(f'tr[data-profile-row="{name}"]')


def close_panel(page: Page) -> None:
    """Escape only works once the panel is open, and it opens a moment after the answer lands."""
    expect(page.locator("#panel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#panel")).to_be_hidden()


def confirm(page: Page) -> None:
    expect(page.locator("#confirm-dialog")).to_be_visible()
    page.locator("#confirm-ok").click()


def delete_profiles(page: Page, base_url: str, query: str) -> None:
    open_profiles(page, base_url, query)
    if page.locator('#profiles-table input[form="profile-bulk"]').count() == 0:
        return
    page.locator('[data-select-all="profile-bulk"]').check()
    page.click("#bulk-delete")
    confirm(page)
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã xóa")
    expect(page.locator('#profiles-table input[form="profile-bulk"]')).to_have_count(0)


def clean_up(page: Page, base_url: str, t: str) -> None:
    delete_profiles(page, base_url, f"e2e-{t}")
    delete_proxies(page, base_url, f"e2e-{t}")
    delete_gmail(page, base_url, f"e2e-{t}")


def pick_proxy(page: Page, query: str) -> None:
    """The picker loads once on focus and again 250 ms after typing: wait for the filtered list
    (one match) so the click does not land on a list that is being replaced."""
    page.fill("#panel #f-proxy-q", query)
    options = page.locator('#panel button[data-pick="proxy"]:not([data-id=""])')
    expect(options).to_have_count(1)
    options.first.click()


def pick_gmail(page: Page, email: str) -> None:
    page.fill("#panel #f-gmail-q", email)
    page.locator(f'#panel button[data-pick="gmail"][data-label="{email}"]').click()


def test_add_a_profile_with_a_proxy_and_two_gmail_accounts_and_regenerate_its_fingerprint(
    page: Page, base_url: str
) -> None:
    t = tag()
    name, proxy_name = f"e2e-{t}", f"E2E {t}"
    mails = [f"e2e-{t}-a@example.com", f"e2e-{t}-b@example.com"]
    try:
        open_proxies(page, base_url)
        add_proxy(page, name=proxy_name, scheme="http", host=f"e2e-{t}.example.com", port="8080")
        open_gmail(page, base_url)
        for mail in mails:
            add_account(page, mail, f"mat-khau-{t}")

        open_profiles(page, base_url)
        page.click("#add-profile")
        page.fill("#panel #f-name", name)
        page.select_option("#panel #f-os", "linux")
        pick_proxy(page, f"e2e-{t}")
        expect(page.locator("#panel [data-picked]")).to_contain_text(proxy_name)
        for mail in mails:
            pick_gmail(page, mail)
        expect(page.locator("#panel .pick-chip")).to_have_count(2)
        page.locator("#panel").get_by_role("button", name="Thêm profile").click()
        expect(page.locator("#panel")).to_be_hidden(timeout=SLOW)

        created = row(page, name)
        expect(created).to_contain_text(proxy_name)
        expect(created).to_contain_text(mails[0])
        expect(created.locator(".chip", has_text="+1")).to_be_visible()
        expect(created).to_contain_text("Linux")

        # a Gmail account belongs to one profile: it is no longer on offer
        page.click("#add-profile")
        page.fill("#panel #f-gmail-q", f"e2e-{t}")
        expect(page.locator("#panel .picker-results .none")).to_contain_text("Không tìm thấy")
        close_panel(page)

        # the edit panel shows the fingerprint; "Tạo lại fingerprint" swaps only that block
        created.get_by_role("button", name=f"Sửa {name}").click()
        fp = page.locator("#panel #fp-box")
        expect(fp).to_contain_text("Mozilla/5.0")
        expect(fp).to_contain_text(re.compile(r"\d{3,4}\u00d7\d{3,4}"))
        before = fp.locator("dd").nth(1).inner_text()
        page.fill("#panel #f-notes", f"chưa lưu {t}")
        page.select_option("#panel #regen-os", "macos")
        page.click("#panel #regenerate")
        confirm(page)
        expect(fp.locator("dd").nth(1)).not_to_have_text(before, timeout=SLOW)
        expect(page.locator("#toasts .toast").last).to_contain_text("Đã tạo lại fingerprint")
        expect(page.locator("#panel #f-notes")).to_have_value(f"chưa lưu {t}")  # not lost
        close_panel(page)
        expect(row(page, name)).to_contain_text("macOS")
    finally:
        clean_up(page, base_url, t)


def test_clone_opens_the_copy_and_delete_removes_one_row_then_many(
    page: Page, base_url: str
) -> None:
    t = tag()
    name = f"e2e-{t}"
    copy = f"{name} (bản sao)"
    try:
        open_profiles(page, base_url)
        page.click("#add-profile")
        page.fill("#panel #f-name", name)
        page.fill("#panel #f-notes", "ghi chú gốc")
        page.locator("#panel").get_by_role("button", name="Thêm profile").click()
        expect(page.locator("#panel")).to_be_hidden(timeout=SLOW)

        row(page, name).get_by_role("button", name=f"Nhân bản {name}").click()
        expect(page.locator("#confirm-message")).to_contain_text("Không chép")
        confirm(page)
        expect(page.locator("#panel #f-name")).to_have_value(copy, timeout=SLOW)
        expect(page.locator("#panel #f-notes")).to_have_value("ghi chú gốc")
        close_panel(page)
        expect(row(page, copy)).to_be_visible()

        row(page, copy).get_by_role("button", name=f"Xóa {copy}").click()
        expect(page.locator("#confirm-message")).to_contain_text("đăng nhập")
        confirm(page)
        expect(row(page, copy)).to_have_count(0)
        expect(row(page, name)).to_be_visible()

        delete_profiles(page, base_url, name)
        expect(row(page, name)).to_have_count(0)
    finally:
        clean_up(page, base_url, t)
