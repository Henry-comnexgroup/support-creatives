"""Camoucat must launch inside the container with what the image already holds."""

from urllib.parse import quote

import pytest

pytestmark = pytest.mark.linux

PAGE = "<title>ok</title><p>Xin chào, trình duyệt đã chạy</p>"


def test_camoucat_opens_headless_and_reads_title() -> None:
    from camoucat.sync_api import Camoucat

    with Camoucat(headless=True, telemetry=False) as browser:
        page = browser.new_page()
        page.goto("data:text/html;charset=utf-8," + quote(PAGE))

        assert page.title() == "ok"
        assert page.inner_text("p") == "Xin chào, trình duyệt đã chạy"
