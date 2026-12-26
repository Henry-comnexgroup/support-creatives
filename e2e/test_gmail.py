"""SPEC-gmail-accounts success criteria in a real browser against the bench.

Only made-up addresses (e2e-<tag>@example.com) are used and nothing leaves the machine.
Every test removes what it created.
"""

import base64
import hashlib
import hmac
import os
import re
import struct
import time
import uuid
from typing import Any

from playwright.sync_api import Browser, Page, expect

from e2e.conftest import new_context
from e2e.test_chat import delete_open_conversation, new_conversation


def tag() -> str:
    return uuid.uuid4().hex[:8]


def new_key() -> str:
    return base64.b32encode(os.urandom(10)).decode()


def code_at(secret: str, at: float) -> str:
    """RFC 6238, written out here on purpose so the check does not reuse the app's own code."""
    key = base64.b32decode(secret)
    digest = hmac.new(key, struct.pack(">Q", int(at) // 30), hashlib.sha1).digest()
    offset = digest[-1] & 15
    return f"{(struct.unpack('>I', digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 10**6:06d}"


def open_gmail(page: Page, base_url: str, query: str = "") -> None:
    page.goto(f"{base_url}/gmail" + (f"?q={query}" if query else ""))
    expect(page.locator("#gmail-table")).to_be_visible()


def delete_rows_matching(page: Page, base_url: str, query: str) -> None:
    open_gmail(page, base_url, query)
    if page.locator('#gmail-table input[form="gmail-bulk"]').count() == 0:
        return
    page.locator('[data-select-all="gmail-bulk"]').check()
    page.click("#bulk-delete")
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã xóa")
    expect(page.locator('#gmail-table input[form="gmail-bulk"]')).to_have_count(0)


def add_account(
    page: Page, email: str, password: str, *, profile: bool = False, **extra: str
) -> None:
    """Add through the panel. Since D34 the panel makes a profile by default: only the D34 test
    keeps that (`profile=True`); the optional fields sit in "Thông tin khác"."""
    page.click("#add-gmail")
    page.fill("#panel #f-email", email)
    page.fill("#panel #f-password", password)
    if not profile:
        page.locator("#panel").get_by_label("Tạo profile riêng cho Gmail này").uncheck()
    if extra:
        page.locator("#panel").get_by_text("Thông tin khác").click()
    for name, value in extra.items():
        page.fill(f"#panel #f-{name}", value)
    page.locator("#panel").get_by_role("button", name="Thêm tài khoản").click()
    expect(page.locator("#panel")).to_be_hidden(timeout=20_000)  # Tự chọn checks proxies first


def paste_list(page: Page, text: str) -> None:
    """The import panel, without the D34 profiles (they have their own test)."""
    page.click("#import-gmail")
    page.fill("#panel #f-text", text)
    page.locator("#panel").get_by_label(
        "Tạo profile và tự gắn proxy cho mỗi tài khoản mới"
    ).uncheck()
    page.locator("#panel").get_by_role("button", name="Nhập").click()


def row(page: Page, email: str):  # type: ignore[no-untyped-def]
    return page.locator(f'tr[data-gmail-row="{email}"]')


def displayed_code_is_current(page: Page, secret: str) -> str:
    shown = page.locator("#gmail-totp-code").inner_text()
    now = time.time()
    assert shown in {code_at(secret, now), code_at(secret, now - 2)}, shown
    return shown


def test_secrets_stay_out_of_the_table_and_the_panel_gives_a_live_2fa_code(
    page: Page, base_url: str
) -> None:
    t = tag()
    email, password, key = f"e2e-{t}@example.com", f"mat-khau-{t}", new_key()
    open_gmail(page, base_url)
    add_account(page, email, password, totp_secret=key, backup_codes=f"ma-{t}-1\nma-{t}-2")

    content = page.content()
    for secret in (password, key, f"ma-{t}-1"):
        assert secret not in content
    # D38: no 2FA column in the list any more; the login panel below shows the code
    expect(row(page, email)).to_be_visible()

    row(page, email).get_by_role("button", name=f"Đăng nhập {email}").click()
    panel = page.locator("#panel")
    expect(panel.locator("#gmail-password")).to_have_text(password)
    expect(panel.locator("#gmail-backup-codes")).to_contain_text(f"ma-{t}-2")
    expect(page.locator("#gmail-totp-code")).to_have_text(re.compile(r"^\d{6}$"))
    first = displayed_code_is_current(page, key)
    left = int(page.locator("[data-countdown]").inner_text())
    assert 0 <= left <= 30

    # the countdown runs in the browser and the box asks for a new code once the period ends
    expect(page.locator("#gmail-totp-code")).not_to_have_text(first, timeout=36_000)
    displayed_code_is_current(page, key)

    page.keyboard.press("Escape")
    expect(page.locator("#gmail-totp")).to_have_count(0)
    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_blank_secrets_are_kept_and_the_clear_box_drops_the_2fa_key(
    page: Page, base_url: str
) -> None:
    t = tag()
    email, password, key = f"e2e-{t}@example.com", f"mat-khau-{t}", new_key()
    open_gmail(page, base_url)
    add_account(page, email, password, totp_secret=key, backup_codes=f"ma-{t}")

    row(page, email).get_by_role("button", name=f"Sửa {email}").click()
    expect(page.locator("#panel #f-password")).to_have_value("")
    expect(page.locator("#panel #f-totp_secret")).to_have_value("")
    expect(page.locator("#panel")).to_contain_text("Đã lưu")
    page.fill("#panel #f-notes", "đã sửa")
    page.locator("#panel").get_by_role("button", name="Lưu thay đổi").click()
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, email)).to_contain_text("đã sửa")

    row(page, email).get_by_role("button", name=f"Sửa {email}").click()
    page.check("#panel input[name=clear_totp]")
    page.locator("#panel").get_by_role("button", name="Lưu thay đổi").click()
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, email).locator(".chip")).to_have_count(0)

    row(page, email).get_by_role("button", name=f"Đăng nhập {email}").click()
    expect(page.locator("#panel #gmail-password")).to_have_text(password)
    expect(page.locator("#panel #gmail-backup-codes")).to_have_text(f"ma-{t}")
    expect(page.locator("#gmail-totp")).to_have_count(0)
    page.keyboard.press("Escape")

    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_pasting_a_list_reports_each_line_without_echoing_passwords(
    page: Page, base_url: str
) -> None:
    t = tag()
    lines = [
        f"e2e-{t}-a@example.com|mat-khau-a",
        f"e2e-{t}-b@example.com:mat-khau-b",
        f"e2e-{t}-c@example.com\tmat|khau|c",
        f"e2e-{t}-a@example.com|mat-khau-lai",
        "khong-phai-email|mat-khau-bi-mat-e",
        f"e2e-{t}-d@example.com",
    ]
    open_gmail(page, base_url)
    paste_list(page, "\n".join(lines))

    expect(page.locator("[data-import-added]")).to_have_attribute("data-import-added", "3")
    expect(page.locator("[data-import-duplicates]")).to_have_attribute(
        "data-import-duplicates", "1"
    )
    expect(page.locator("#panel")).to_contain_text("Dòng 5")
    expect(page.locator("#panel")).to_contain_text("Dòng 6")
    assert "mat-khau-bi-mat-e" not in page.locator("#panel").inner_text()
    page.locator("#panel").get_by_role("button", name="Xong").click()

    email_c = f"e2e-{t}-c@example.com"
    row(page, email_c).get_by_role("button", name=f"Đăng nhập {email_c}").click()
    expect(page.locator("#panel #gmail-password")).to_have_text("mat|khau|c")
    page.keyboard.press("Escape")

    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_a_four_column_line_keeps_the_code_and_the_muse_cookie(page: Page, base_url: str) -> None:
    """D38: `email|password|code|cookie`; no profile is made, so no real Muse login happens."""
    t = tag()
    email, code, cookie = f"e2e-{t}-k@example.com", f"MA-{t}", f"c_user=1000{t}; xs=xs-{t}"
    three = f"e2e-{t}-j@example.com"  # the user's file: email|password|cookie
    open_gmail(page, base_url)
    paste_list(
        page,
        f"{email}|mat-khau-{t}|{code}|{cookie}\n{three}|mat-khau-{t}|hatch_sess=s-{t}; datr=d-{t}",
    )

    expect(page.locator("[data-import-added]")).to_have_attribute("data-import-added", "2")
    expect(page.locator("[data-import-with-cookie]")).to_have_attribute(
        "data-import-with-cookie", "2"
    )
    assert code not in page.locator("#panel").inner_text()
    page.locator("#panel").get_by_role("button", name="Xong").click()

    # localhost is a secure page, so the button uses the Clipboard API: headless Chromium needs
    # the permission (over http by IP the app falls back to execCommand, tested above)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=base_url)
    open_gmail(page, base_url, f"e2e-{t}")
    expect(row(page, email).locator(".cookie-preview")).to_have_text(cookie[:16] + "…")
    row(page, email).get_by_role("button", name=f"Sao chép cookie của {email}").click()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã sao chép.")
    assert page.evaluate("() => navigator.clipboard.readText()") == cookie

    row(page, email).get_by_role("button", name=f"Sửa {email}").click()
    # the content lands in the hidden panel first; it opens once htmx settles, and only an open
    # panel closes on Escape
    expect(page.locator("#panel")).to_be_visible()
    expect(page.locator("#panel")).to_contain_text("Đã lưu 2 cookie · Chưa thử.")
    assert cookie not in page.locator("#panel").inner_html()
    page.keyboard.press("Escape")
    expect(page.locator("#panel")).to_be_hidden()  # it slides out before the row is clickable

    row(page, email).get_by_role("button", name=f"Đăng nhập {email}").click()
    expect(page.locator("#panel")).to_be_visible()
    expect(page.locator("#panel #gmail-extra-code")).to_have_text(code)
    page.keyboard.press("Escape")
    expect(page.locator("#panel")).to_be_hidden()

    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_change_the_status_of_several_accounts_then_delete_them(page: Page, base_url: str) -> None:
    t = tag()
    open_gmail(page, base_url)
    paste_list(page, "\n".join(f"e2e-{t}-{n}@example.com|p{n}" for n in range(3)))
    page.locator("#panel").get_by_role("button", name="Xong").click()

    open_gmail(page, base_url, f"e2e-{t}")
    page.locator('[data-select-all="gmail-bulk"]').check()
    expect(page.locator('[data-selected-count="gmail-bulk"]')).to_have_text("3 đã chọn")
    page.select_option("#gmail-bulk select[name=new_status]", "disabled")
    page.click("#bulk-status")

    expect(page.locator("#toasts .toast").last).to_contain_text("Đã đổi 3 tài khoản sang Bị khóa.")
    expect(page.locator("#gmail-table .pill", has_text="Bị khóa")).to_have_count(3)
    page.select_option("select[name=status]", "disabled")  # the list filter
    expect(page.locator("#gmail-table tbody tr[data-gmail-row]")).to_have_count(3)

    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_copy_works_when_the_page_has_no_clipboard_api(
    browser: Browser, admin_state: dict[str, Any], base_url: str
) -> None:
    """Over plain http by IP the browser hides navigator.clipboard; the button must still copy."""
    t = tag()
    email, password = f"e2e-{t}@example.com", f"mat-khau-{t}"
    context = new_context(browser, storage_state=admin_state)
    context.add_init_script("Object.defineProperty(navigator, 'clipboard', {value: undefined})")
    page = context.new_page()
    try:
        open_gmail(page, base_url)
        add_account(page, email, password)
        row(page, email).get_by_role("button", name=f"Đăng nhập {email}").click()
        page.locator("#panel").get_by_role("button", name="Sao chép mật khẩu").click()
        expect(page.locator("#toasts .toast").last).to_contain_text("Đã sao chép.")

        page.keyboard.press("Escape")
        page.focus("input[name=q]")
        page.keyboard.press("Control+V")
        expect(page.locator("input[name=q]")).to_have_value(password)
        page.fill("input[name=q]", "")
        delete_rows_matching(page, base_url, f"e2e-{t}")
    finally:
        context.close()


def test_adding_a_gmail_makes_its_profile_and_deleting_it_removes_both(
    page: Page, base_url: str
) -> None:
    """D34 (SPEC-amend-d34, criteria 1, 6, 7): email and password only, the defaults do the rest."""
    t = tag()
    email = f"e2e-{t}@example.com"
    open_gmail(page, base_url)
    add_account(page, email, f"mat-khau-{t}", profile=True)

    expect(page.locator("#toasts .toast").last).to_contain_text(f"profile “{email}”")
    cell = page.locator(f'[data-gmail-profile="{email}"]')
    expect(cell).to_contain_text(email)  # the profile is named after the email
    page.goto(f"{base_url}/profiles?q=e2e-{t}")
    expect(page.locator(f'tr[data-profile-row="{email}"]')).to_have_count(1)

    # On a bench with Muse the new Gmail is in the chat picker (usable with a live proxy, or
    # listed with its reason). Never pick it: picking starts a real muse.ai login.
    new_conversation(page, base_url, f"e2e-{t} d34")
    if page.locator("#muse-tool").count():
        picker = page.locator("#muse-tool .muse-picker")
        expect(picker).to_be_visible(timeout=20_000)
        options = picker.get_by_label("Gmail Muse").locator("option", has_text=email)
        expect(options).to_have_count(1)
    delete_open_conversation(page)

    open_gmail(page, base_url, f"e2e-{t}")
    row(page, email).get_by_role("button", name=f"Xóa {email}").click()
    dialog = page.locator("#confirm-dialog")
    expect(dialog).to_contain_text(f"profile “{email}”")
    dialog.get_by_role("button", name="Xóa").click()
    expect(page.locator("#toasts .toast").last).to_contain_text(
        f"Đã xóa tài khoản {email} và profile “{email}”."
    )
    page.goto(f"{base_url}/profiles?q=e2e-{t}")
    expect(page.locator(f'tr[data-profile-row="{email}"]')).to_have_count(0)


def test_pasting_proxies_beside_gmails_hands_out_only_live_ones(page: Page, base_url: str) -> None:
    """D35 (SPEC-amend-d35, criteria 1, 2, 7): proxies and accounts in one paste. A dead proxy is
    stored as Lỗi and never handed out; the accounts start as Đang dùng, each with its profile."""
    t = tag()
    emails = [f"e2e-{t}-{n}@example.com" for n in (1, 2)]
    open_gmail(page, base_url)
    page.click("#import-gmail")
    page.fill("#panel #f-proxy-text", f"http://e2e-{t}:p@127.0.0.1:9")  # nothing listens there
    page.fill("#panel #f-text", "\n".join(f"{email}  p#{n}" for n, email in enumerate(emails)))
    page.locator("#panel").get_by_role("button", name="Nhập", exact=True).click()

    expect(page.locator("[data-import-proxies]")).to_be_visible(timeout=60_000)
    expect(page.locator("[data-proxies-dead]")).to_have_attribute("data-proxies-dead", "1")
    assert "p#0" not in page.locator("#panel").inner_text()
    for email in emails:
        given = page.locator(f'[data-assigned-email="{email}"]')
        expect(given).to_have_count(1)
        expect(given).not_to_have_text(re.compile(r"127\.0\.0\.1:9\b"))  # a live one, or none
    page.locator("#panel").get_by_role("button", name="Xong").click()

    open_gmail(page, base_url, f"e2e-{t}")
    expect(page.locator("#gmail-table .pill", has_text="Đang dùng")).to_have_count(2)

    # On a bench with Muse the new accounts are in the chat picker. Never pick one: picking
    # starts a real muse.ai login.
    new_conversation(page, base_url, f"e2e-{t} d35")
    if page.locator("#muse-tool").count():
        picker = page.locator("#muse-tool .muse-picker")
        expect(picker).to_be_visible(timeout=20_000)
        for email in emails:
            options = picker.get_by_label("Gmail Muse").locator("option", has_text=email)
            expect(options).to_have_count(1)
    delete_open_conversation(page)

    delete_rows_matching(page, base_url, f"e2e-{t}")  # the accounts and their own profiles
    page.goto(f"{base_url}/proxies?q=127.0.0.1")
    dead = page.locator('tr[data-proxy-row="127.0.0.1"]', has_text=f"e2e-{t}")
    expect(dead).to_contain_text("Lỗi")
    dead.get_by_role("button", name="Xóa 127.0.0.1:9").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(dead).to_have_count(0)
