"""D37: "Xem và thao tác" on the bench: a profile's browser seen and clicked through the web.

Runs only when the bench runs SC_BROWSER_DISPLAY=stream (skipped otherwise, e.g. in window mode).
The profile has no proxy (machine IP), as in test_browser_runtime.
"""

import subprocess

import pytest
from playwright.sync_api import Page, expect

from e2e.test_browser_runtime import CONTAINER, OPEN_SECONDS, add_profile, cell, close_if_running
from e2e.test_profiles import SLOW, clean_up, open_profiles, row, tag


def _bench_display() -> str:
    try:
        found = subprocess.run(  # noqa: S603
            ["docker", "exec", CONTAINER, "printenv", "SC_BROWSER_DISPLAY"],  # noqa: S607
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return found.stdout.strip().lower()


@pytest.fixture
def stream_bench() -> None:
    if _bench_display() != "stream":
        pytest.skip("the bench is not in SC_BROWSER_DISPLAY=stream")


@pytest.mark.usefixtures("stream_bench")
def test_open_a_profile_then_see_and_click_its_live_screen(page: Page, base_url: str) -> None:
    t = tag()
    name = f"e2e-{t}"
    try:
        add_profile(page, base_url, name)
        open_profiles(page, base_url, name)
        row(page, name).get_by_role("button", name=f"Mở trình duyệt {name}").click()
        expect(cell(page, name)).to_contain_text("Đang chạy", timeout=OPEN_SECONDS)

        link = row(page, name).get_by_role("link", name=f"Xem và thao tác {name}")
        with page.context.expect_page() as opened:
            link.click()
        view = opened.value
        expect(view.locator("#sv-status")).to_have_attribute(
            "data-state", "connected", timeout=SLOW
        )
        canvas = view.locator("#sv-screen canvas")
        expect(canvas).to_be_visible()
        assert view.evaluate("document.querySelector('#sv-screen canvas').width") == 1920
        box = canvas.bounding_box()
        assert box is not None
        view.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        expect(view.locator("#sv-status")).to_have_attribute("data-state", "connected")
        view.close()

        row(page, name).get_by_role("button", name=f"Tắt trình duyệt {name}").click()
        expect(cell(page, name)).to_have_attribute(
            "data-browser-state", "idle", timeout=OPEN_SECONDS
        )
    finally:
        close_if_running(page, base_url, t)
        clean_up(page, base_url, t)
