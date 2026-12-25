"""SPEC-identity success criteria in a real browser against the bench."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass

import pytest
from playwright.sync_api import Browser, Page, expect

from e2e.conftest import new_context, ui_change_password, ui_login

NEW_PASSWORD = "mat-khau-e2e-cua-thanh-vien"


@dataclass
class Member:
    email: str
    name: str
    page: Page


def admin_creates_user(admin: Page, base_url: str, email: str, name: str) -> str:
    # filter on the new email first: the refreshed table follows the filter, and the bench may
    # already hold more than one page of e2e users
    admin.goto(f"{base_url}/users?q={email}")
    admin.click("#add-user")
    admin.fill("#panel #f-name", name)
    admin.fill("#panel #f-email", email)
    admin.locator("#panel").get_by_role("button", name="Tạo tài khoản").click()
    temp = admin.locator("#temp-password").inner_text()
    admin.locator("#panel").get_by_role("button", name="Xong").click()
    expect(admin.locator("#panel")).to_be_hidden()
    expect(admin.locator(f'tr[data-user-row="{email}"]')).to_be_visible()  # table refreshed itself
    return temp.strip()


@pytest.fixture
def member(page: Page, browser: Browser, base_url: str) -> Iterator[Member]:
    """A brand-new member who has completed the forced first-login password change."""
    tag = uuid.uuid4().hex[:8]
    email, name = f"e2e-{tag}@example.com", f"Thành viên E2E {tag}"
    temp = admin_creates_user(page, base_url, email, name)
    context = new_context(browser)
    member_page = context.new_page()
    ui_login(member_page, base_url, email, temp)
    assert member_page.url.endswith("/account/password")
    ui_change_password(member_page, temp, NEW_PASSWORD)
    yield Member(email, name, member_page)
    context.close()


def test_first_login_forces_a_password_change(page: Page, anon_page: Page, base_url: str) -> None:
    tag = uuid.uuid4().hex[:8]
    email = f"e2e-{tag}@example.com"
    temp = admin_creates_user(page, base_url, email, f"Người mới {tag}")

    ui_login(anon_page, base_url, email, temp)
    expect(anon_page).to_have_url(f"{base_url}/account/password")
    expect(anon_page.get_by_text("Bạn cần đặt mật khẩu mới")).to_be_visible()
    anon_page.goto(f"{base_url}/_ui")
    expect(anon_page).to_have_url(f"{base_url}/account/password")

    ui_change_password(anon_page, temp, NEW_PASSWORD)
    # a new member has no profile access since D27, so stays on the home page
    expect(anon_page).to_have_url(f"{base_url}/")
    expect(anon_page.locator("#toasts .toast")).to_contain_text("Đã đổi mật khẩu.")


def test_member_sees_chat_and_the_media_store_only(member: Member, base_url: str) -> None:
    member.page.goto(f"{base_url}/")

    menu = member.page.locator(".sb-nav a")
    expect(menu).to_have_text(["Chat", "Kho media"])  # D27
    assert member.page.goto(f"{base_url}/proxies").status == 403
    member.page.goto(f"{base_url}/")
    expect(member.page.locator(".sb-sec", has_text="Quản trị")).to_have_count(0)
    expect(member.page.locator('a[href="/users"]')).to_have_count(0)
    response = member.page.goto(f"{base_url}/users")
    assert response is not None and response.status == 403


def test_view_only_role_shows_the_list_without_edit_buttons(
    page: Page, member: Member, base_url: str
) -> None:
    role_name = f"E2E xem {uuid.uuid4().hex[:6]}"
    page.goto(f"{base_url}/roles")
    page.click("#add-role")
    page.fill("#panel #f-name", role_name)
    page.locator('#panel input[value="users.view"]').check()
    page.locator("#panel").get_by_role("button", name="Tạo nhóm").click()
    expect(page.locator("#roles-table")).to_contain_text(role_name)

    page.goto(f"{base_url}/users?q={member.email}")
    page.get_by_role("button", name=f"Sửa {member.email}").click()
    page.locator("#panel label.check", has_text=role_name).locator("input").check()
    page.locator("#panel").get_by_role("button", name="Lưu thay đổi").click()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã lưu")
    expect(page.locator(f'tr[data-user-row="{member.email}"]')).to_contain_text(role_name)

    member.page.goto(f"{base_url}/users")
    expect(member.page.locator("#users-table")).to_be_visible()
    expect(member.page.get_by_role("button", name="Thêm tài khoản")).to_have_count(0)
    expect(member.page.locator("#users-table button[aria-label^='Sửa ']")).to_have_count(0)

    # tidy the bench: take the role away again, then delete it
    page.get_by_role("button", name=f"Sửa {member.email}").click()
    page.locator("#panel label.check", has_text=role_name).locator("input").uncheck()
    page.locator("#panel").get_by_role("button", name="Lưu thay đổi").click()
    page.goto(f"{base_url}/roles")
    page.get_by_role("button", name=f"Xóa nhóm {role_name}").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(page.locator("#roles-table")).not_to_contain_text(role_name)


def test_locking_a_member_ends_their_session_and_htmx_goes_to_login(
    page: Page, member: Member, base_url: str
) -> None:
    member.page.goto(f"{base_url}/_ui")
    expect(member.page.locator("#toast-hx-demo")).to_be_visible()

    page.goto(f"{base_url}/users?q={member.email}")
    page.get_by_role("button", name=f"Khóa {member.email}").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Khóa").click()
    expect(page.locator("#toasts .toast").last).to_contain_text(f"Đã khóa {member.email}")

    member.page.click("#toast-hx-demo")  # an htmx request on a dead session
    expect(member.page).to_have_url(f"{base_url}/login")


def test_logout_returns_to_login_with_a_toast(member: Member, base_url: str) -> None:
    member.page.goto(f"{base_url}/")
    member.page.click(".sb-user")
    member.page.get_by_role("menuitem", name="Đăng xuất").click()

    expect(member.page).to_have_url(f"{base_url}/login")
    expect(member.page.locator("#toasts .toast")).to_contain_text("Bạn đã đăng xuất.")
    member.page.goto(f"{base_url}/")
    expect(member.page).to_have_url(f"{base_url}/login?next=/")
