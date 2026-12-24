"""SPEC-xpaths success criteria in a real browser against the bench.

Every XPath made here has the code e2e_<tag>.… and is removed again when the test ends.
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


def add_xpath(page: Page, code: str, value: str, description: str = "") -> None:
    page.click("#add-xpath")
    page.fill("#panel #f-code", code)
    page.fill("#panel #f-value", value)
    if description:
        page.fill("#panel #f-description", description)
    page.locator("#panel").get_by_role("button", name="Thêm XPath").click()
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, code)).to_be_visible()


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
    code = f"{mine}.login.email_input"
    open_xpaths(page, base_url)

    page.click("#add-xpath")
    page.fill("#panel #f-code", code)
    page.fill("#panel #f-value", "//div[")
    page.locator("#panel").get_by_role("button", name="Thêm XPath").click()
    expect(page.locator("#panel .err")).to_contain_text("Cú pháp XPath không đúng")
    expect(page.locator("#panel #f-code")).to_have_value(code)  # what was typed stays

    page.fill("#panel #f-value", FIRST)
    page.locator("#panel").get_by_role("button", name="Thêm XPath").click()
    expect(page.locator("#panel")).to_be_hidden()
    expect(row(page, code)).to_be_visible()
    expect(row(page, code).locator(".xpath-value")).to_have_text(FIRST)
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã thêm XPath")


def test_a_code_in_use_and_a_bad_code_are_told_apart(page: Page, base_url: str, mine: str) -> None:
    code = f"{mine}.login.next"
    open_xpaths(page, base_url)
    add_xpath(page, code, "//button")

    page.click("#add-xpath")
    page.fill("#panel #f-code", code)
    page.fill("#panel #f-value", "//a")
    page.locator("#panel").get_by_role("button", name="Thêm XPath").click()
    expect(page.locator("#panel .err")).to_contain_text("Mã định danh này đã có.")

    page.fill("#panel #f-code", "Sai Ma")
    page.locator("#panel").get_by_role("button", name="Thêm XPath").click()
    expect(page.locator("#panel .err")).to_contain_text("Mã định danh gồm chữ thường")
    page.locator("#panel").get_by_role("button", name="Hủy").click()
    expect(page.locator("#panel")).to_be_hidden()


def test_edit_keeps_the_code_and_the_history_can_bring_an_old_value_back(
    page: Page, base_url: str, mine: str
) -> None:
    code = f"{mine}.login.email_input"
    open_xpaths(page, base_url)
    add_xpath(page, code, FIRST, "Ô email")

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
    keep, drop = f"{mine}.login.keep", f"{mine}.login.drop"
    open_xpaths(page, base_url)
    add_xpath(page, keep, "//a")
    add_xpath(page, drop, "//b")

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
