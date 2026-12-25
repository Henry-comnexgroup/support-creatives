"""D20: open and close buttons show only an icon; the words are in `title` and `aria-label`."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from lxml import html

from app.modules.browser_runtime import service
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.profiles.conftest import add_profile


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app


def profile(app: FastAPI, name: str) -> int:
    with app.state.sessionmaker() as db:
        return add_profile(db, name).id


def button(page: str, xpath: str) -> html.HtmlElement:
    found = html.fromstring(page).xpath(xpath)
    assert len(found) == 1, xpath
    return found[0]


def assert_icon_only(element: html.HtmlElement, words: str) -> None:
    assert element.tag == "button"
    assert element.text_content().strip() == ""  # nothing written on the button
    assert element.xpath("./svg"), "the icon"
    assert element.get("title") == words
    assert element.get("aria-label") == words


def test_bulk_open_and_close_are_icons_with_a_hover_title(
    ready: FastAPI, client: TestClient
) -> None:
    profile(ready, "Máy 1")
    page = client.get("/profiles").text

    opener = button(page, '//*[@id="bulk-browser-open"]')
    assert_icon_only(opener, "Mở trình duyệt các profile đã chọn")
    assert opener.get("hx-post") == "/browser/open-many"
    closer = button(page, '//*[@id="bulk-browser-close"]')
    assert_icon_only(closer, "Tắt trình duyệt các profile đã chọn")
    assert closer.get("hx-post") == "/browser/close-many"


def test_row_open_and_close_are_icons_with_a_hover_title(
    ready: FastAPI, client: TestClient
) -> None:
    pid = profile(ready, "Máy 7")
    page = client.get("/profiles").text
    assert_icon_only(
        button(page, f'//button[@hx-post="/browser/{pid}/open"]'), "Mở trình duyệt Máy 7"
    )

    service.open_profile(ready, pid, "an")
    wait_until(lambda: service.runtime_of(ready).status(pid).state == "running")
    page = client.get("/profiles").text
    assert_icon_only(
        button(page, f'//button[@hx-post="/browser/{pid}/close"]'), "Tắt trình duyệt Máy 7"
    )
    assert_icon_only(
        button(page, f'//button[@hx-get="/browser/{pid}/screen"]'), "Xem màn hình Máy 7"
    )


def test_the_polling_cell_targets_itself_not_the_inherited_table(
    ready: FastAPI, client: TestClient
) -> None:
    """#profiles-table declares hx-target="this"; a child without its own hx-target inherits it,
    and its outerHTML swap then replaces the whole table (found on the bench, 2026-12-25)."""
    launcher = ready.state.browser_launcher_factory()
    launcher.delay = 2  # stay "Đang mở…" long enough to render the polling cell
    pid = profile(ready, "Máy 9")
    service.open_profile(ready, pid, "an")
    page = client.get("/profiles").text

    polling = button(page, f'//*[@id="browser-cell-{pid}"]')
    assert polling.get("hx-trigger") == "every 2s"
    assert polling.get("hx-target") == "this"
    assert html.fromstring(page).xpath('//*[@id="profiles-table"]')[0].get("hx-target") == "this"
