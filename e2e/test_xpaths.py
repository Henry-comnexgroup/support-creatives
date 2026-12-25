"""SPEC-xpaths success criteria in a real browser against the bench.

Every XPath made here is in the group e2e_<tag>, so its code starts with e2e_<tag>.
It is removed again when the test ends.
"""

import uuid

import pytest
from playwright.sync_api import Page, expect

FIRST = '//input[@type="email"]'
SECOND = "//input[@name='identifier']"


def tag() -> str:
    return uuid.uuid4().hex[:8]


def open_xpaths(page: Page, base_url: str, query: str = "") -> None:
    page.goto(f"{base_url}/xpaths" + (f"?q={query}" if query else ""))
    expect(page.locator("#xpaths-table")).to_be_visible()


def row(page: Page, code: str):  # type: ignore[no-untyped-def]
    return page.locator(f'tr[data-xpath-row="{code}"]')


def fill_new(page: Page, group: str, description: str, value: str) -> None:
    page.fill("#panel #f-group", group)
    page.fill("#panel #f-description", description)
    page.fill("#panel #f-value", value)


def submit_add(page: Page) -> None:
    page.locator("#panel").get_by_role("button", name="Thêm XPath").click()


def add_xpath(page: Page, group: str, description: str, value: str, code: str) -> None:
    """Add through the panel and check the preview showed the code that was then issued."""
    page.click("#add-xpath")
    fill_new(page, group, description, value)
    expect(page.locator("#code-preview code")).to_have_text(code)
    expect(page.locator("#code-preview")).to_contain_text("Mã chính thức được chốt khi lưu.")
    submit_add(page)
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, code)).to_be_visible()
    expect(page.locator("#toasts .toast").last).to_contain_text(f"Đã thêm XPath {code}.")


def delete_xpath(page: Page, code: str) -> None:
    row(page, code).get_by_role("button", name=f"Xóa {code}").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(row(page, code)).to_have_count(0)


@pytest.fixture
def mine(page: Page, base_url: str):  # type: ignore[no-untyped-def]
    """A unique prefix for this test; whatever is left under it is deleted afterwards."""
    prefix = f"e2e_{tag()}"
    yield prefix
    open_xpaths(page, base_url, prefix)
    while (left := page.locator("tr[data-xpath-row]")).count():
        delete_xpath(page, left.first.get_attribute("data-xpath-row") or "")


def test_a_wrong_xpath_is_refused_with_a_message_then_a_right_one_is_saved(
    page: Page, base_url: str, mine: str
) -> None:
    code = f"{mine}.o_nhap_email"
    open_xpaths(page, base_url)

    page.click("#add-xpath")
    expect(page.locator("#panel #f-code")).to_have_count(0)  # the code is never typed
    fill_new(page, mine, "Ô nhập email", "//div[")
    expect(page.locator("#code-preview code")).to_have_text(code)
    submit_add(page)
    expect(page.locator("#f-value-err")).to_contain_text("Cú pháp XPath không đúng")
    expect(page.locator("#panel #f-group")).to_have_value(mine)  # what was typed stays
    expect(page.locator("#panel #f-description")).to_have_value("Ô nhập email")

    page.fill("#panel #f-value", FIRST)
    submit_add(page)
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, code)).to_be_visible()
    expect(row(page, code).locator(".xpath-value")).to_have_text(FIRST)
    expect(page.locator("#toasts .toast").last).to_contain_text(f"Đã thêm XPath {code}.")


def test_a_bad_group_and_a_missing_description_are_refused_with_a_reason(
    page: Page, base_url: str, mine: str
) -> None:
    open_xpaths(page, base_url)
    page.click("#add-xpath")

    fill_new(page, "Sai Nhom", "Nút tiếp theo", "//button")
    submit_add(page)
    expect(page.locator("#f-group-err")).to_contain_text("Nhóm gồm chữ thường")
    expect(page.locator("#panel")).to_be_visible()
    page.locator("#panel").get_by_role("button", name="Hủy").click()
    expect(page.locator("#panel")).to_be_hidden()

    page.click("#add-xpath")  # a fresh panel: nothing is typed over a form being replaced
    fill_new(page, mine, "   ", "//button")  # blanks pass the browser's required check
    expect(page.locator("#panel #f-description")).to_have_value("   ")
    submit_add(page)
    expect(page.locator("#f-description-err")).to_contain_text("Nhập mô tả")
    page.locator("#panel").get_by_role("button", name="Hủy").click()
    expect(page.locator("#panel")).to_be_hidden()
    open_xpaths(page, base_url, mine)
    expect(page.locator("tr[data-xpath-row]")).to_have_count(0)  # nothing was saved


def test_the_same_description_gets_a_number_and_a_deleted_code_is_never_given_again(
    page: Page, base_url: str, mine: str
) -> None:
    base = f"{mine}.o_nhap_email"
    open_xpaths(page, base_url)
    add_xpath(page, mine, "Ô nhập email", FIRST, base)
    add_xpath(page, mine, "Ô nhập email", SECOND, f"{base}_2")

    delete_xpath(page, f"{base}_2")
    add_xpath(page, mine, "Ô nhập email", SECOND, f"{base}_3")  # _2 was issued once: not again
    expect(row(page, f"{base}_2")).to_have_count(0)


def test_edit_keeps_the_code_and_the_history_can_bring_an_old_value_back(
    page: Page, base_url: str, mine: str
) -> None:
    code = f"{mine}.o_email"
    open_xpaths(page, base_url)
    add_xpath(page, mine, "Ô email", FIRST, code)

    row(page, code).get_by_role("button", name=f"Sửa {code}").click()
    expect(page.locator("#panel #f-code")).to_have_count(0)  # the code cannot be changed
    expect(page.locator("#panel code").first).to_have_text(code)
    page.fill("#panel #f-value", SECOND)
    page.locator("#panel").get_by_role("button", name="Lưu thay đổi").click()
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, code).locator(".xpath-value")).to_have_text(SECOND)

    row(page, code).get_by_role("button", name=f"Lịch sử {code}").click()
    items = page.locator("#panel li[data-revision]")
    expect(items).to_have_count(2)
    expect(items.first).to_contain_text("Đang dùng")
    expect(items.first.locator("code")).to_have_text(SECOND)
    expect(items.last.locator("code")).to_have_text(FIRST)

    items.last.get_by_role("button", name="Dùng lại").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Dùng lại").click()
    expect(items).to_have_count(3)
    expect(items.first.locator("code")).to_have_text(FIRST)
    expect(items.first).to_contain_text("Đang dùng")
    expect(row(page, code).locator(".xpath-value")).to_have_text(FIRST)  # the table behind follows


def test_delete_asks_first_and_the_group_filter_finds_the_rest(
    page: Page, base_url: str, mine: str
) -> None:
    keep, drop = f"{mine}.keep", f"{mine}.drop"
    open_xpaths(page, base_url)
    add_xpath(page, mine, "keep", "//a", keep)
    add_xpath(page, mine, "drop", "//b", drop)

    page.reload()  # the group list is read when the page opens
    page.fill('#xpath-filters input[name="q"]', mine)
    expect(page.locator("tr[data-xpath-row]")).to_have_count(2)
    page.select_option('#xpath-filters select[name="group"]', mine)
    expect(page.locator("tr[data-xpath-row]")).to_have_count(2)

    row(page, drop).get_by_role("button", name=f"Xóa {drop}").click()
    dialog = page.locator("#confirm-dialog")
    expect(dialog).to_contain_text("báo lỗi")
    dialog.get_by_role("button", name="Hủy").click()
    expect(row(page, drop)).to_be_visible()

    delete_xpath(page, drop)
    expect(row(page, keep)).to_be_visible()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã xóa XPath")
