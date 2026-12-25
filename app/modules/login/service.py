"""Gmail login on a profile's browser, started by `browser_runtime.open_profile` once it opened."""

import logging
import random
from typing import Any

from fastapi import FastAPI
from playwright.async_api import TimeoutError as PlaywrightTimeout
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.browser_runtime import service as browser
from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import ProfileGmailAccount
from app.modules.xpaths.service import get_xpath

logger = logging.getLogger(__name__)

LOGIN_URL = "https://muse.ai/"


def active_gmails_of_profile(db: Session, profile_id: int) -> list[GmailAccount]:
    stmt = (
        select(GmailAccount)
        .join(ProfileGmailAccount, ProfileGmailAccount.gmail_account_id == GmailAccount.id)
        .where(
            ProfileGmailAccount.profile_id == profile_id,
            GmailAccount.status == "active",
        )
        .order_by(GmailAccount.id)
    )
    return list(db.scalars(stmt))


def main(app: FastAPI, profile_id: int, url: str = LOGIN_URL) -> tuple[bool, str]:
    """Log a random active Gmail of the profile in. The browser must be opening or running."""
    # 1. Đọc dữ liệu (DB, XPath) TRƯỚC, ngoài luồng trình duyệt
    with app.state.sessionmaker() as db:
        input_email = get_xpath(db, "input.input")
        button_continue = get_xpath(db, "login.button_continue")
        use_password = get_xpath(db, "login.use_password")
        input_password = get_xpath(db, "input.password")
        password_confirm = get_xpath(db, "login.password_confirm")
        error_login = get_xpath(db, "login.error_login")
        accounts = active_gmails_of_profile(db, profile_id)
        if not accounts:
            raise ValueError("Profile chưa có Gmail đang dùng")
        # chọn một lần: email và mật khẩu cùng một tài khoản (không dùng cho bảo mật)
        account = random.choice(accounts)  # noqa: S311
        email = account.email
        password = gmail_service.reveal(app.state.cipher, account).password

    # 2. Chờ "Đang chạy" (chặn luồng này, không phải luồng của runtime)
    runtime = browser.runtime_of(app)
    runtime.wait_running(profile_id, timeout=90)

    # 3. Việc trên trình duyệt: chỉ dùng await của Playwright
    async def action(context: Any) -> tuple[bool, str]:
        page = context.pages[-1] if context.pages else await context.new_page()
        await page.goto(url)

        # Gắn gmail
        await page.locator("xpath=" + input_email).fill(email)
        await page.locator("xpath=" + button_continue).click()

        # Gắn password
        xpath_use_password = page.locator("xpath=" + use_password)
        # chờ tối đa 5 giây, trả về ngay khi phần tử hiện
        await xpath_use_password.wait_for(timeout=5000)
        await xpath_use_password.click()

        await page.locator("xpath=" + input_password).fill(password)
        xpath_password_confirm = page.locator("xpath=" + password_confirm)
        # chờ tối đa 5 giây, trả về ngay khi phần tử hiện
        await xpath_password_confirm.wait_for(timeout=5000)
        await xpath_password_confirm.click()

        # Kiểm tra đăng nhập: chờ thông báo lỗi một lúc, không thấy thì coi là thành công
        loi = page.locator("xpath=" + error_login)
        try:
            await loi.first.wait_for(state="visible", timeout=5000)
        except PlaywrightTimeout:
            return True, "Đăng nhập thành công"
        return False, (await loi.first.inner_text()).strip()

    return runtime.submit_on(profile_id, action, timeout=60).result()


def run_after_open(app: FastAPI, profile_id: int) -> None:
    """Entry point of the thread `open_profile` starts. Never raises; never logs the login."""
    try:
        ok, message = main(app, profile_id)
    except ValueError as error:  # chưa có Gmail đang dùng: việc bình thường, không phải lỗi
        logger.warning("Login of profile %s skipped: %s", profile_id, error)
    except Exception:
        logger.exception("Login of profile %s failed", profile_id)
    else:
        log = logger.info if ok else logger.warning
        log("Login of profile %s: %s", profile_id, message)
