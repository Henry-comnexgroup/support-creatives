"""D34: the "Profile và proxy" part of the Thêm tài khoản form, in a real browser."""

from collections.abc import Callable, Iterator

import pytest
from fastapi import FastAPI
from playwright.sync_api import Page, expect
from sqlalchemy import select

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.proxies.models import Proxy
from tests.integration.profiles.conftest import FakeGenerator

pytestmark = pytest.mark.browser


@pytest.fixture
def fake_fingerprints(live_app: FastAPI) -> Iterator[None]:
    """The live app is shared by the session: put Camoucat back afterwards."""
    before = getattr(live_app.state, "fingerprint_generator", None)
    live_app.state.fingerprint_generator = FakeGenerator()
    yield
    live_app.state.fingerprint_generator = before


def add_proxy(app: FastAPI, name: str, host: str) -> int:
    with app.state.sessionmaker() as db:
        proxy = Proxy(name=name, scheme="http", host=host, port=8080, status="ok")
        db.add(proxy)
        db.commit()
        return proxy.id


def proxy_of(app: FastAPI, email: str) -> int | None:
    with app.state.sessionmaker() as db:
        stmt = (
            select(Profile.proxy_id)
            .join(ProfileGmailAccount, ProfileGmailAccount.profile_id == Profile.id)
            .join(GmailAccount, GmailAccount.id == ProfileGmailAccount.gmail_account_id)
            .where(GmailAccount.email == email)
        )
        return db.scalar(stmt)


def open_add_panel(page: Page) -> None:
    page.goto("/gmail")
    page.click("#add-gmail")
    expect(page.get_by_text("Profile và proxy")).to_be_visible()


def test_switching_the_part_off_disables_its_fields(page_as: Callable[..., Page]) -> None:
    page = page_as("admin")
    open_add_panel(page)
    toggle = page.get_by_label("Tạo profile riêng cho Gmail này")
    auto = page.get_by_label("Tự chọn proxy đang sống")
    expect(toggle).to_be_checked()
    expect(auto).to_be_enabled()

    toggle.uncheck()
    expect(auto).to_be_disabled()
    expect(page.get_by_label("Không gắn proxy")).to_be_disabled()

    toggle.check()
    expect(auto).to_be_enabled()


def test_pick_a_proxy_from_the_pool(
    live_app: FastAPI, page_as: Callable[..., Page], fake_fingerprints: None
) -> None:
    proxy_id = add_proxy(live_app, "Kho chọn tay D34", "10.34.0.1")
    page = page_as("admin")
    open_add_panel(page)
    picker = page.locator('[data-setup-panel="pick"]')
    expect(picker).to_be_hidden()

    page.get_by_label("Chọn trong kho").check()
    expect(picker).to_be_visible()
    picker.locator("[data-picker-search]").fill("Kho chọn tay D34")
    picker.locator('[data-pick="proxy"]', has_text="Kho chọn tay D34").click()
    expect(picker.locator("[data-picked]")).to_contain_text("Kho chọn tay D34")

    page.fill("#f-email", "d34-chon-tay@gmail.com")
    page.fill("#f-password", "mat-khau-1")
    page.locator("#panel-body button[type=submit]").click()

    expect(page.locator('[data-gmail-profile="d34-chon-tay@gmail.com"]')).to_contain_text(
        "Kho chọn tay D34"
    )
    assert proxy_of(live_app, "d34-chon-tay@gmail.com") == proxy_id


def test_the_optional_fields_open_on_demand(
    live_app: FastAPI, page_as: Callable[..., Page]
) -> None:
    page = page_as("admin")
    open_add_panel(page)
    totp = page.locator("#f-totp_secret")
    expect(totp).to_be_hidden()

    page.get_by_text("Thông tin khác").click()
    expect(totp).to_be_visible()
    totp.fill("GEZD GNBV GY3T QOJQ GEZD GNBV GY3T QOJQ")
    page.fill("#f-email", "d34-co-2fa@gmail.com")
    page.fill("#f-password", "mat-khau-1")
    page.get_by_label("Tạo profile riêng cho Gmail này").uncheck()
    page.locator("#panel-body button[type=submit]").click()

    # D38: the list has no 2FA column any more; the key is checked in the database below
    expect(page.locator('[data-gmail-row="d34-co-2fa@gmail.com"]')).to_be_visible()
    with live_app.state.sessionmaker() as db:
        account = db.scalar(
            select(GmailAccount).where(GmailAccount.email == "d34-co-2fa@gmail.com")
        )
        assert account is not None
        assert account.has_totp
