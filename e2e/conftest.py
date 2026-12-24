"""End-to-end tests against the running bench (default http://localhost:8000).

Run: SC_BASE_URL=http://localhost:8000 uv run pytest e2e
Needs Chromium for Playwright once: uv run playwright install chromium
"""

import os
from collections.abc import Iterator

import pytest
from playwright.sync_api import Browser, Page, sync_playwright

BASE_URL = os.environ.get("SC_BASE_URL", "http://localhost:8000").rstrip("/")


@pytest.fixture(scope="session")
def base_url() -> str:
    return BASE_URL


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture
def page(browser: Browser) -> Iterator[Page]:
    context = browser.new_context(viewport={"width": 1440, "height": 900}, locale="vi-VN")
    page = context.new_page()
    yield page
    context.close()
