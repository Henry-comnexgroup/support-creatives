"""Browser tests: the real app in this pytest process, driven by Playwright's Chromium.

The app runs in a thread on 127.0.0.1 with a port the OS picks, on a temporary database, and
stops when the session ends: no Docker, no published port, nothing shared with the bench.
Approved for the media + chat branch on 2026-12-25 (tasks/media-chat-plan.md, Open Questions 1).

The database lives for the whole session and the store keeps one row per content, so each test
uploads files no other test uses (see tests/fixtures/media).

Without Chromium (`uv run playwright install chromium`), as in the Docker test image, every
test here is skipped with that reason.
"""

import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI
from playwright.sync_api import Browser, BrowserContext, Page, sync_playwright

from app.config import Settings
from app.main import create_app
from app.modules.identity.models import User
from tests.conftest import create_user, make_settings

PASSWORD = "Mat-khau-trinh-duyet-1"
VIEWPORT = {"width": 1440, "height": 900}
FAILURES = Path(__file__).resolve().parents[2] / "var" / "browser-failures"


@pytest.fixture(scope="session")
def live_settings(tmp_path_factory: pytest.TempPathFactory, migrated_db_template: Path) -> Settings:
    return make_settings(tmp_path_factory.mktemp("live"), migrated_db_template)


@pytest.fixture(scope="session")
def live_app(live_settings: Settings) -> FastAPI:
    return create_app(live_settings)


@pytest.fixture(scope="session")
def live_server(live_app: FastAPI) -> Iterator[str]:
    """The app's base URL, served by uvicorn in a thread for the whole session."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(live_app, log_level="warning", lifespan="on", access_log=False)
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not server.started:
        if time.monotonic() > deadline or not thread.is_alive():
            raise RuntimeError("the live server did not start")
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)
    sock.close()


@pytest.fixture(scope="module")
def browser() -> Iterator[Browser]:
    """Per module: a live Playwright keeps an event loop running, which breaks asyncio.run()."""
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception as exc:
            pytest.skip(f"Chromium for Playwright is not installed ({type(exc).__name__})")
        yield browser
        browser.close()


@pytest.fixture
def new_context(browser: Browser, live_server: str) -> Iterator[Callable[[], BrowserContext]]:
    opened: list[BrowserContext] = []

    def _open() -> BrowserContext:
        context = browser.new_context(
            base_url=live_server, viewport=VIEWPORT, locale="vi-VN", accept_downloads=True
        )
        context.set_default_timeout(10_000)
        opened.append(context)
        return context

    yield _open
    for context in opened:
        context.close()


def login(page: Page, user: User) -> None:
    page.goto("/login")
    page.fill("#f-email", user.email)
    page.fill("#f-password", PASSWORD)
    page.get_by_role("button", name="Đăng nhập").click()
    page.wait_for_url(lambda url: "/login" not in url)


@pytest.fixture
def page_as(
    live_app: FastAPI,
    new_context: Callable[[], BrowserContext],
    request: pytest.FixtureRequest,
) -> Iterator[Callable[..., Page]]:
    """A logged-in page for a new user with the given roles (default: member)."""
    pages: list[Page] = []

    def _open(*roles: str, user: User | None = None) -> Page:
        person = user or create_user(live_app, roles=roles or ("member",), password=PASSWORD)
        page = new_context().new_page()
        login(page, person)
        pages.append(page)
        return page

    yield _open
    failed = getattr(request.node, "rep_call", None)
    if failed is not None and failed.failed:
        FAILURES.mkdir(parents=True, exist_ok=True)
        for n, page in enumerate(pages):
            page.screenshot(path=str(FAILURES / f"{request.node.name}-{n}.png"), full_page=True)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):  # type: ignore[no-untyped-def]
    report = yield
    setattr(item, f"rep_{report.when}", report)
    return report
