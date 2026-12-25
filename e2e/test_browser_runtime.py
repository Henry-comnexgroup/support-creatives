"""SPEC-browser-runtime in a real browser against the bench.

The bench really opens Camoucat. The good proxy is a tiny HTTP/CONNECT proxy run inside the app
container (`docker exec`), so no port is opened on the Windows host; the app and Firefox both reach
it at 127.0.0.1 (Firefox only skips a proxy when the *destination* is loopback). It exits by itself
after a few minutes. Every test removes the profiles and proxies it made and closes its browsers.
"""

import subprocess
import textwrap
from collections.abc import Iterator

import pytest
from playwright.sync_api import Page, expect

from e2e.test_profiles import SLOW, clean_up, confirm, open_profiles, pick_proxy, row, tag
from e2e.test_proxies import add_proxy, open_proxies

CONTAINER = "support-creatives-app-1"
OPEN_SECONDS = 90_000

PROXY_SCRIPT = textwrap.dedent(
    """
    import select, socket, socketserver, sys, threading, urllib.parse

    def pipe(a, b):
        socks = [a, b]
        while True:
            ready, _, _ = select.select(socks, [], [], 60)
            if not ready:
                return
            for s in ready:
                data = s.recv(65536)
                if not data:
                    return
                (b if s is a else a).sendall(data)

    class H(socketserver.StreamRequestHandler):
        def handle(self):
            line = self.rfile.readline().decode("latin-1").split()
            if len(line) < 3:
                return
            method, target = line[0], line[1]
            headers = []
            while True:
                h = self.rfile.readline()
                if h in (b"\\r\\n", b"\\n", b""):
                    break
                headers.append(h)
            try:
                if method == "CONNECT":
                    host, port = target.rsplit(":", 1)
                    up = socket.create_connection((host, int(port)), timeout=20)
                    self.wfile.write(b"HTTP/1.1 200 Connection established\\r\\n\\r\\n")
                else:
                    u = urllib.parse.urlsplit(target)
                    up = socket.create_connection((u.hostname, u.port or 80), timeout=20)
                    path = (u.path or "/") + ("?" + u.query if u.query else "")
                    head = f"{method} {path} HTTP/1.1\\r\\n".encode()
                    up.sendall(head + b"".join(headers) + b"\\r\\n")
                pipe(self.connection, up)
            except OSError:
                pass

    class S(socketserver.ThreadingTCPServer):
        daemon_threads = True
        allow_reuse_address = True

    server = S(("127.0.0.1", 0), H)
    print(server.server_address[1], flush=True)
    threading.Timer(300, lambda: __import__("os")._exit(0)).start()
    server.serve_forever()
    """
)


@pytest.fixture
def temp_proxy() -> Iterator[int]:
    """Start the proxy in the bench container and give its port; stop it afterwards."""
    process = subprocess.Popen(  # noqa: S603
        ["docker", "exec", "-i", CONTAINER, "python", "-"],  # noqa: S607
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        assert process.stdin is not None and process.stdout is not None
        process.stdin.write(PROXY_SCRIPT)
        process.stdin.close()
        port = int(process.stdout.readline().strip())
        yield port
    finally:
        process.terminate()
        process.wait(timeout=30)
    # the proxy also exits by itself a few minutes later, in case `docker exec` leaves it behind


def add_profile(page: Page, base_url: str, name: str, proxy_query: str = "") -> None:
    open_profiles(page, base_url)
    page.click("#add-profile")
    page.fill("#panel #f-name", name)
    page.select_option("#panel #f-os", "linux")
    if proxy_query:
        pick_proxy(page, proxy_query)
    page.locator("#panel").get_by_role("button", name="Thêm profile").click()
    expect(page.locator("#panel")).to_be_hidden(timeout=SLOW)


def cell(page: Page, name: str):  # type: ignore[no-untyped-def]
    return row(page, name).locator('[id^="browser-cell-"]')


def close_if_running(page: Page, base_url: str, t: str) -> None:
    """Turn off any browser the test left on, so deleting the profile is not skipped."""
    open_profiles(page, base_url, f"e2e-{t}")
    # Row buttons only: the bulk bar's "Tắt trình duyệt các profile…" matches the name too (D20).
    for button in (
        page.locator(".browser-actions").get_by_role("button", name="Tắt trình duyệt").all()
    ):
        button.click()
    expect(
        page.locator('[data-browser-state="running"], [data-browser-state="stopping"]')
    ).to_have_count(0, timeout=OPEN_SECONDS)


def test_open_a_profile_with_a_working_proxy_look_at_its_screen_and_turn_it_off(
    page: Page, base_url: str, temp_proxy: int
) -> None:
    t = tag()
    name = f"e2e-{t}"
    try:
        open_proxies(page, base_url)
        add_proxy(page, name=f"e2e-{t}", scheme="http", host="127.0.0.1", port=str(temp_proxy))
        add_profile(page, base_url, name, f"e2e-{t}")  # the proxy picker searches names

        open_profiles(page, base_url, name)
        expect(cell(page, name)).to_have_attribute("data-browser-state", "idle")
        row(page, name).get_by_role("button", name=f"Mở trình duyệt {name}").click()
        expect(cell(page, name)).to_contain_text("Đang mở", timeout=SLOW)
        expect(cell(page, name)).to_contain_text("Đang chạy", timeout=OPEN_SECONDS)
        expect(cell(page, name)).not_to_contain_text("IP máy")
        expect(page.locator("#browser-count")).not_to_have_text("0 trình duyệt đang chạy")

        row(page, name).get_by_role("button", name=f"Xem màn hình {name}").click()
        shot = page.locator("#panel img.screen-shot")
        expect(shot).to_be_visible()
        page.wait_for_function(
            "document.querySelector('#panel img.screen-shot').naturalWidth > 0", timeout=SLOW
        )
        page.keyboard.press("Escape")

        row(page, name).get_by_role("button", name=f"Tắt trình duyệt {name}").click()
        expect(cell(page, name)).to_have_attribute(
            "data-browser-state", "idle", timeout=OPEN_SECONDS
        )
        expect(row(page, name).get_by_role("button", name=f"Mở trình duyệt {name}")).to_be_visible()
    finally:
        close_if_running(page, base_url, t)
        clean_up(page, base_url, t)


def test_a_broken_proxy_does_not_open_and_says_why(page: Page, base_url: str) -> None:
    t = tag()
    name = f"e2e-{t}"
    try:
        open_proxies(page, base_url)
        add_proxy(page, name=f"e2e-{t}", scheme="http", host="127.0.0.1", port="1")
        add_profile(page, base_url, name, "127.0.0.1")

        open_profiles(page, base_url, name)
        row(page, name).get_by_role("button", name=f"Mở trình duyệt {name}").click()
        failed = cell(page, name)
        expect(failed).to_have_attribute("data-browser-state", "failed", timeout=OPEN_SECONDS)
        expect(failed).to_contain_text("Không mở được")
        assert (failed.locator("[title]").first.get_attribute("title") or "").strip()
        # it can be tried again
        expect(row(page, name).get_by_role("button", name=f"Mở trình duyệt {name}")).to_be_visible()
    finally:
        close_if_running(page, base_url, t)
        clean_up(page, base_url, t)


def test_a_profile_without_a_proxy_runs_on_the_machine_ip(page: Page, base_url: str) -> None:
    t = tag()
    name = f"e2e-{t}"
    try:
        add_profile(page, base_url, name)

        open_profiles(page, base_url, name)
        row(page, name).get_by_role("button", name=f"Mở trình duyệt {name}").click()
        expect(cell(page, name)).to_contain_text("Đang chạy · IP máy", timeout=OPEN_SECONDS)

        row(page, name).get_by_role("button", name=f"Tắt trình duyệt {name}").click()
        expect(cell(page, name)).to_have_attribute(
            "data-browser-state", "idle", timeout=OPEN_SECONDS
        )
    finally:
        close_if_running(page, base_url, t)
        clean_up(page, base_url, t)


def test_open_and_close_several_profiles_at_once(page: Page, base_url: str) -> None:
    t = tag()
    names = [f"e2e-{t}-{i}" for i in range(2)]
    try:
        for name in names:
            add_profile(page, base_url, name)
        open_profiles(page, base_url, f"e2e-{t}")
        page.locator('[data-select-all="profile-bulk"]').check()
        for bulk_id, words in (
            ("#bulk-browser-open", "Mở trình duyệt các profile đã chọn"),
            ("#bulk-browser-close", "Tắt trình duyệt các profile đã chọn"),
        ):  # D20: icon only, the words show on hover
            expect(page.locator(bulk_id)).to_have_attribute("title", words)
            expect(page.locator(bulk_id)).to_have_text("")
        page.click("#bulk-browser-open")
        for name in names:
            expect(cell(page, name)).to_contain_text("Đang chạy", timeout=OPEN_SECONDS * 2)
        expect(page.locator("#browser-count")).to_contain_text("trình duyệt đang chạy")
        # Opening reloads the table (profilesChanged), which clears the ticks: select again.
        page.locator('[data-select-all="profile-bulk"]').check()
        page.click("#bulk-browser-close")
        for name in names:
            expect(cell(page, name)).to_have_attribute(
                "data-browser-state", "idle", timeout=OPEN_SECONDS
            )
    finally:
        close_if_running(page, base_url, t)
        clean_up(page, base_url, t)


def test_confirm_helper_is_importable() -> None:
    assert callable(confirm)
