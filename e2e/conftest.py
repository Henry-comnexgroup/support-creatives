"""End-to-end tests against the running bench (default http://localhost:8000).

Run: uv run pytest e2e
Settings come from the environment, or from var/e2e.env (not committed):
  SC_BASE_URL            bench URL (default http://localhost:8000)
  SC_E2E_ADMIN_EMAIL     the bench admin (SC_ADMIN_EMAIL of the bench)
  SC_E2E_ADMIN_PASSWORD  the password e2e uses for that admin
  SC_ADMIN_PASSWORD      the bench's first-admin password; used once to set SC_E2E_ADMIN_PASSWORD
Needs Chromium for Playwright once: uv run playwright install chromium
"""

import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Browser, BrowserContext, Page, expect, sync_playwright

ENV_FILE = Path(__file__).resolve().parents[1] / "var" / "e2e.env"
if ENV_FILE.exists():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())

BASE_URL = os.environ.get("SC_BASE_URL", "http://localhost:8000").rstrip("/")
VIEWPORT = {"width": 1440, "height": 900}
FAILURES = Path(__file__).resolve().parents[1] / "var" / "e2e-failures"


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):  # type: ignore[no-untyped-def]
    report = yield
    setattr(item, f"rep_{report.when}", report)
    return report


def _screenshot_if_failed(request: pytest.FixtureRequest, page: Page, label: str) -> None:
    failed = any(
        getattr(request.node, f"rep_{when}", None) is not None
        and getattr(request.node, f"rep_{when}").failed
        for when in ("setup", "call")
    )
    if failed:
        FAILURES.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(FAILURES / f"{request.node.name}-{label}.png"), full_page=True)


def ui_login(page: Page, base_url: str, email: str, password: str) -> None:
    page.goto(f"{base_url}/login")
    page.fill("#f-email", email)
    page.fill("#f-password", password)
    page.get_by_role("button", name="Đăng nhập").click()
    page.wait_for_load_state("networkidle")


def ui_change_password(page: Page, current: str, new: str) -> None:
    page.fill("#f-current_password", current)
    page.fill("#f-new_password", new)
    page.fill("#f-confirm_password", new)
    page.get_by_role("button", name="Đổi mật khẩu").click()
    page.wait_for_load_state("networkidle")


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


def new_context(browser: Browser, **options: Any) -> BrowserContext:
    return browser.new_context(viewport=VIEWPORT, locale="vi-VN", **options)


@pytest.fixture(scope="session")
def admin_state(browser: Browser, base_url: str) -> Iterator[dict[str, Any]]:
    """Log the bench admin in once; on a fresh bench, swap the first-admin password first."""
    email = os.environ["SC_E2E_ADMIN_EMAIL"]
    password = os.environ["SC_E2E_ADMIN_PASSWORD"]
    context = new_context(browser)
    page = context.new_page()
    ui_login(page, base_url, email, password)
    if page.url.startswith(f"{base_url}/login"):
        ui_login(page, base_url, email, os.environ["SC_ADMIN_PASSWORD"])
        assert page.url.endswith("/account/password"), page.url
        ui_change_password(page, os.environ["SC_ADMIN_PASSWORD"], password)
    expect(page.locator(".sb-user")).to_be_visible()
    state = context.storage_state()
    context.close()
    yield state
    # log this run's admin session out so runs do not pile up sessions on the bench
    context = new_context(browser, storage_state=state)
    page = context.new_page()
    page.goto(f"{base_url}/")
    page.click(".sb-user")
    page.get_by_role("menuitem", name="Đăng xuất").click()
    page.wait_for_url(f"{base_url}/login")
    context.close()


# D40 (N9): rows e2e makes, by their exact shapes. A run stopped half way (bench 2026-12-26: the
# session restarted) leaves them behind, so they are swept at the start and at the end of a run.
LEFTOVER_PROXY_NAME = re.compile(r"^Hỏng [0-9a-f]{8} \d$")  # test_proxies, on 127.0.0.1:1
LEFTOVER_PROXY_HOST = re.compile(r"^e2e-[0-9a-f]{8}(-[a-z0-9]+)?\.example\.com$")
LEFTOVER_GMAIL = re.compile(r"^e2e-[0-9a-f]{8}(-[a-z0-9]+)?@example\.com$")


def _sweep_rows(page: Page, url: str, row: str, form: str, keep_label: bool, pattern: Any) -> int:
    """Tick the rows whose host/email (or label) matches `pattern` and delete them in one go."""
    page.goto(url)
    ticked = 0
    for tr in page.locator(f"tr[{row}]").all():
        box = tr.locator(f'input[form="{form}"]')
        if box.count() == 0:
            continue
        label = (box.get_attribute("aria-label") or "").removeprefix("Chọn ")
        value = label if keep_label else (tr.get_attribute(row) or "")
        if pattern.match(value):
            box.check()
            ticked += 1
    if ticked:
        page.click("#bulk-delete")
        page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
        expect(page.locator("#toasts .toast").last).to_contain_text("Đã xóa")
    return ticked


def sweep_leftovers(browser: Browser, base_url: str, state: dict[str, Any]) -> None:
    context = new_context(browser, storage_state=state)
    page = context.new_page()
    try:
        swept = (
            _sweep_rows(
                page,
                f"{base_url}/proxies?q=Hỏng",
                "data-proxy-row",
                "proxy-bulk",
                True,
                LEFTOVER_PROXY_NAME,
            )
            + _sweep_rows(
                page,
                f"{base_url}/proxies?q=e2e-",
                "data-proxy-row",
                "proxy-bulk",
                False,
                LEFTOVER_PROXY_HOST,
            )
            + _sweep_rows(
                page,
                f"{base_url}/gmail?q=e2e-",
                "data-gmail-row",
                "gmail-bulk",
                False,
                LEFTOVER_GMAIL,
            )
        )
        if swept:
            print(f"e2e: swept {swept} leftover row(s) of an earlier run")
    except Exception as error:  # a sweep never fails the run
        print(f"e2e: leftover sweep skipped: {error}")
    finally:
        context.close()


@pytest.fixture(scope="session", autouse=True)
def leftovers_swept(browser: Browser, base_url: str, admin_state: dict[str, Any]) -> Iterator[None]:
    sweep_leftovers(browser, base_url, admin_state)
    yield
    sweep_leftovers(browser, base_url, admin_state)


@pytest.fixture
def page(
    browser: Browser, admin_state: dict[str, Any], request: pytest.FixtureRequest
) -> Iterator[Page]:
    """A page logged in as the bench admin (shared session: do not log it out)."""
    context = new_context(browser, storage_state=admin_state)
    page = context.new_page()
    yield page
    _screenshot_if_failed(request, page, "admin")
    context.close()


@pytest.fixture
def anon_page(browser: Browser) -> Iterator[Page]:
    context = new_context(browser)
    page = context.new_page()
    yield page
    context.close()
