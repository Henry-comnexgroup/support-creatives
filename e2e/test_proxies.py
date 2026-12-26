"""SPEC-proxies success criteria in a real browser against the bench.

Only broken proxies (127.0.0.1:1) and never-checked fake hosts are used, so nothing leaves the
machine. Every test removes what it created.
"""

import uuid

from playwright.sync_api import Page, expect


def tag() -> str:
    return uuid.uuid4().hex[:8]


def open_proxies(page: Page, base_url: str, query: str = "") -> None:
    page.goto(f"{base_url}/proxies" + (f"?q={query}" if query else ""))
    expect(page.locator("#proxies-table")).to_be_visible()


def delete_rows_matching(page: Page, base_url: str, query: str) -> None:
    open_proxies(page, base_url, query)
    if page.locator('#proxies-table input[form="proxy-bulk"]').count() == 0:
        return
    page.locator('[data-select-all="proxy-bulk"]').check()
    page.click("#bulk-delete")
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã xóa")
    expect(page.locator('#proxies-table input[form="proxy-bulk"]')).to_have_count(0)


def add_proxy(
    page: Page, *, name: str, scheme: str, host: str, port: str, user: str = "", password: str = ""
) -> None:
    page.click("#add-proxy")
    page.fill("#panel #f-name", name)
    page.select_option("#panel #f-scheme", scheme)
    page.fill("#panel #f-host", host)
    page.fill("#panel #f-port", port)
    page.fill("#panel #f-username", user)
    page.fill("#panel #f-password", password)
    page.locator("#panel").get_by_role("button", name="Thêm proxy").click()
    expect(page.locator("#panel")).to_be_hidden()


def test_socks5_password_is_never_shown_until_revealed(page: Page, base_url: str) -> None:
    t = tag()
    secret = f"bi-mat-{t}"
    open_proxies(page, base_url)
    add_proxy(
        page,
        name=f"E2E {t}",
        scheme="socks5",
        host=f"e2e-{t}.example.com",
        port="1080",
        user="u",
        password=secret,
    )

    row = page.locator(f'tr[data-proxy-row="e2e-{t}.example.com"]')
    expect(row).to_contain_text(f"socks5://e2e-{t}.example.com:1080")
    assert secret not in page.content()

    row.get_by_role("button", name=f"Sửa E2E {t}").click()
    expect(page.locator("#panel #f-password")).to_have_value("")
    page.get_by_role("button", name="Hiện mật khẩu đang lưu").click()
    expect(page.locator("#proxy-password-value")).to_have_text(secret)
    page.keyboard.press("Escape")

    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_import_reports_each_line(page: Page, base_url: str) -> None:
    t = tag()
    lines = [
        # a line without a scheme makes the server probe the host to detect the type, and these
        # hosts do not exist, so every line here names its scheme
        f"http://e2e-{t}-a.example.com:8080",
        f"https://user:pass@e2e-{t}-b.example.com:8080",
        f"http://user:pass@e2e-{t}-c.example.com:3128",
        f"socks5://u:p@e2e-{t}-d.example.com:1080",
        f"http://e2e-{t}-a.example.com:8080",
        "khong-hop-le",
    ]
    open_proxies(page, base_url)
    page.click("#import-proxies")
    page.fill("#panel #f-text", "\n".join(lines))
    page.locator("#panel").get_by_role("button", name="Nhập").click()

    expect(page.locator("[data-import-added]")).to_have_attribute("data-import-added", "4")
    expect(page.locator("[data-import-duplicates]")).to_have_attribute(
        "data-import-duplicates", "1"
    )
    expect(page.locator("#panel")).to_contain_text("Dòng 6")
    page.locator("#panel").get_by_role("button", name="Xong").click()
    expect(page.locator(f'tr[data-proxy-row="e2e-{t}-d.example.com"]')).to_be_visible()

    delete_rows_matching(page, base_url, f"e2e-{t}")


def test_checking_broken_proxies_one_by_one_and_together(page: Page, base_url: str) -> None:
    t = tag()
    open_proxies(page, base_url)
    for n in (1, 2):
        add_proxy(
            page,
            name=f"Hỏng {t} {n}",
            scheme="http",
            host="127.0.0.1",
            port="1",
            user=f"e2e-{t}-{n}",
            password="p",
        )

    try:
        open_proxies(page, base_url, f"Hỏng {t}")
        first = page.locator("#proxies-table tbody tr").first
        first.get_by_role("button", name="Kiểm tra").click()
        expect(first).to_contain_text("Lỗi")
        expect(page.locator("#toasts .toast").last).to_contain_text("Không kết nối được tới proxy")

        page.locator('[data-select-all="proxy-bulk"]').check()
        expect(page.locator('[data-selected-count="proxy-bulk"]')).to_have_text("2 đã chọn")
        page.click("#check-selected")
        expect(page.locator("[data-check-progress]")).to_contain_text(
            "Đã kiểm tra xong 2 proxy", timeout=20_000
        )
        expect(page.locator("#proxies-table tbody tr", has_text="Lỗi")).to_have_count(2)
    finally:  # D40 (N9): a failing check still removes its two proxies
        delete_rows_matching(page, base_url, f"Hỏng {t}")
