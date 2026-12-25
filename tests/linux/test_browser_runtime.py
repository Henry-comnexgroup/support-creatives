"""CamoucatLauncher against real Camoucat inside the test image (no network: only 127.0.0.1)."""

import asyncio
import contextlib
import os
import threading
import time
from collections.abc import Awaitable, Callable, Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx2
import pytest

from app.config import Settings
from app.modules.browser_runtime.launcher import CamoucatLauncher, ContextHandle
from app.modules.browser_runtime.options import camoucat_options
from app.modules.browser_runtime.runtime import BrowserRuntime, PreparedOpen, ProfileClosed
from app.modules.profiles import fingerprint
from app.modules.proxies import checker
from tests.support import proxies
from tests.support.browser import FakeLaunchSpec

pytestmark = pytest.mark.linux

SITE_HOST = "127.0.0.2"
PAGE = b"<!doctype html><title>Trang thu</title><p id=x>Xin chao</p>"
PROBE = """() => {
  const gl = document.createElement('canvas').getContext('webgl');
  const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
  const widths = ['Arial', 'Times New Roman', 'Courier New', 'DejaVu Sans', 'Liberation Serif',
                  'Noto Sans', 'Segoe UI', 'Tahoma', 'Verdana', 'Georgia'].map((family) => {
    const span = document.createElement('span');
    span.style.cssText = `font: 40px "${family}", monospace; position: absolute;`;
    span.textContent = 'mmmmmmmmmmlli WQ';
    document.body.appendChild(span);
    const width = span.offsetWidth;
    span.remove();
    return width;
  });
  return {
    ua: navigator.userAgent,
    screen: [screen.width, screen.height],
    cores: navigator.hardwareConcurrency,
    gpu: ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : null,
    fonts: widths,
  };
}"""


class _PageHandler(BaseHTTPRequestHandler):
    seen: list[str]

    def do_GET(self) -> None:
        self.seen.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(PAGE)))
        self.end_headers()
        self.wfile.write(PAGE)

    def log_message(self, *args: object) -> None:
        pass


@contextlib.contextmanager
def page_server(host: str = "127.0.0.1") -> Iterator[tuple[int, list[str]]]:
    """A throwaway site that records the path of every request it gets."""
    seen: list[str] = []
    handler = type("Handler", (_PageHandler,), {"seen": seen})
    server = ThreadingHTTPServer((host, 0), handler)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1], seen
    finally:
        server.shutdown()
        server.server_close()


def run(scenario: Callable[[CamoucatLauncher], Awaitable[None]]) -> None:
    async def main() -> None:
        launcher = CamoucatLauncher()
        await launcher.start()
        try:
            await scenario(launcher)
        finally:
            await launcher.stop()

    asyncio.run(main())


def make_spec(tmp_path: Path, proxy: dict | None = None) -> FakeLaunchSpec:
    """The app's real path: generate, pack, unpack (what the database round trip does)."""
    fp = fingerprint.unpack(fingerprint.pack(fingerprint.generate("windows")))
    return FakeLaunchSpec(fingerprint=fp, data_dir=tmp_path / "profile", proxy=proxy)


def settings() -> Settings:
    return Settings(_env_file=None, env="test", browser_headed=False)


async def probe(handle: ContextHandle, url: str) -> dict[str, Any]:
    page = handle.context.pages[-1]
    await page.goto(url)
    return await page.evaluate(PROBE)


def test_opens_through_http_proxy_and_proxy_forwards_the_request(tmp_path: Path) -> None:
    # The site is on 127.0.0.2 so it is clearly not the proxy itself.
    with (
        page_server(SITE_HOST) as (site, site_seen),
        proxies.ip_echo_server(proxies.GEOIP_KNOWN_IP) as echo,
    ):
        exit_ip = httpx2.get(f"http://127.0.0.1:{echo}/text", trust_env=False).text
        proxy_seen: list[str] = []
        with proxies.http_proxy(seen=proxy_seen) as proxy_port:
            spec = make_spec(tmp_path, {"server": f"http://127.0.0.1:{proxy_port}"})
            options = camoucat_options(spec, exit_ip, settings())
            # Test only: Firefox sends loopback traffic around any proxy unless told otherwise.
            options["firefox_user_prefs"] = {"network.proxy.allow_hijacking_localhost": True}

            async def scenario(launcher: CamoucatLauncher) -> None:
                handle = await launcher.launch(options)
                try:
                    page = handle.context.pages[-1]
                    await page.goto(f"http://{SITE_HOST}:{site}/via-proxy")
                    assert await page.inner_text("#x") == "Xin chao"
                    await asyncio.sleep(0.3)
                    url, title = handle.current_page_info()
                    assert url.endswith("/via-proxy")
                    assert title == "Trang thu"
                finally:
                    await handle.close()

            run(scenario)
        assert any(path.endswith("/via-proxy") for path in proxy_seen)
        assert "/via-proxy" in site_seen


def test_cookie_storage_and_fingerprint_survive_reopening(tmp_path: Path) -> None:
    with page_server() as (site, _seen):
        spec = make_spec(tmp_path)
        options = camoucat_options(spec, proxies.GEOIP_KNOWN_IP, settings())
        url = f"http://127.0.0.1:{site}/"
        first: dict[str, Any] = {}

        async def first_open(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            try:
                first.update(await probe(handle, url))
                page = handle.context.pages[-1]
                await page.evaluate(
                    "() => { document.cookie = 'k=v; max-age=86400'; localStorage.a = 'b' }"
                )
            finally:
                await handle.close()

        async def second_open(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            try:
                again = await probe(handle, url)
                page = handle.context.pages[-1]
                assert await page.evaluate("() => document.cookie") == "k=v"
                assert await page.evaluate("() => localStorage.a") == "b"
                for key in ("ua", "screen", "cores", "gpu", "fonts"):
                    assert again[key] == first[key], key
            finally:
                await handle.close()

        run(first_open)
        run(second_open)
        assert first["ua"] and first["cores"]


def test_dead_proxy_fails_the_check_and_the_site_gets_nothing() -> None:
    with page_server() as (site, site_seen):
        result = asyncio.run(
            checker.check(
                f"http://127.0.0.1:{proxies.closed_port()}",
                url=f"http://127.0.0.1:{site}/",
                timeout=3,
                geoip=None,
            )
        )
        assert result.ok is False
        assert site_seen == []


def test_without_proxy_opens_directly_with_the_machine_ip_for_geoip(tmp_path: Path) -> None:
    with page_server() as (site, site_seen), proxies.ip_echo_server(proxies.GEOIP_KNOWN_IP) as echo:
        machine_ip = httpx2.get(f"http://127.0.0.1:{echo}/text", trust_env=False).text
        spec = make_spec(tmp_path, None)
        options = camoucat_options(spec, machine_ip, settings())
        assert "proxy" not in options
        assert options["geoip"] == machine_ip

        async def scenario(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            try:
                page = handle.context.pages[-1]
                await page.goto(f"http://127.0.0.1:{site}/direct")
                assert await page.inner_text("#x") == "Xin chao"
            finally:
                await handle.close()

        run(scenario)
        assert "/direct" in site_seen


def test_screenshot_is_a_valid_png_and_close_fires_on_closed(tmp_path: Path) -> None:
    with page_server() as (site, _seen):
        options = camoucat_options(make_spec(tmp_path), proxies.GEOIP_KNOWN_IP, settings())

        async def scenario(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            closed: list[int] = []
            handle.on_closed(lambda: closed.append(1))
            page = handle.context.pages[-1]
            await page.goto(f"http://127.0.0.1:{site}/")
            png = await handle.screenshot()
            assert png.startswith(b"\x89PNG\r\n\x1a\n")
            assert len(png) > 1000
            await handle.close()
            await asyncio.sleep(0.2)
            assert closed == [1]

        run(scenario)


def _children(pid: int) -> list[int]:
    found: list[int] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/stat") as stat:
                fields = stat.read().rsplit(")", 1)[1].split()
        except OSError:
            continue
        if int(fields[1]) == pid:
            found.append(int(entry))
    return found


def _tree_memory_kb(root: int) -> dict[str, tuple[int, int]]:
    """{process name: (RSS kB, PSS kB)} summed over every descendant of `root`."""
    totals: dict[str, tuple[int, int]] = {}
    queue = _children(root)
    while queue:
        pid = queue.pop()
        queue.extend(_children(pid))
        try:
            argv0 = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode()
            name = argv0.rsplit("/", 1)[-1] or Path(f"/proc/{pid}/comm").read_text().strip()
            rss = pss = 0
            for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines():
                if line.startswith("Rss:"):
                    rss = int(line.split()[1])
                elif line.startswith("Pss:"):
                    pss = int(line.split()[1])
        except OSError:
            continue
        old = totals.get(name, (0, 0))
        totals[name] = (old[0] + rss, old[1] + pss)
    return totals


def test_measure_ram_of_one_browser(tmp_path: Path) -> None:
    with page_server() as (site, _seen):
        options = camoucat_options(make_spec(tmp_path), proxies.GEOIP_KNOWN_IP, settings())
        measured: dict[str, tuple[int, int]] = {}

        async def scenario(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            try:
                await handle.context.pages[-1].goto(f"http://127.0.0.1:{site}/")
                await asyncio.sleep(3)
                measured.update(_tree_memory_kb(os.getpid()))
            finally:
                await handle.close()

        run(scenario)
        driver = measured.pop("node", (0, 0))
        browser_rss = sum(v[0] for v in measured.values()) / 1024
        browser_pss = sum(v[1] for v in measured.values()) / 1024
        print(
            f"\nRAM_MEASURE one browser, process tree without the Playwright node driver: "
            f"RSS={browser_rss:.0f} MB, PSS={browser_pss:.0f} MB; "
            f"node driver RSS={driver[0] / 1024:.0f} MB; "
            f"by process: { {k: round(v[0] / 1024) for k, v in measured.items()} }"
        )
        assert browser_rss > 50


def test_opening_gives_no_h264_encoder_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """libavcodec is in the image (D19), so Camoucat has no `no_h264_encoder` LeakWarning."""
    options = camoucat_options(make_spec(tmp_path), proxies.GEOIP_KNOWN_IP, settings())

    async def scenario(launcher: CamoucatLauncher) -> None:
        handle = await launcher.launch(options)
        await handle.close()

    with caplog.at_level("WARNING"):
        run(scenario)
    assert "H.264" not in caplog.text, caplog.text


def test_webcodecs_supports_h264_encoding(tmp_path: Path) -> None:
    with page_server() as (site, _seen):
        options = camoucat_options(make_spec(tmp_path), proxies.GEOIP_KNOWN_IP, settings())
        answer: dict[str, Any] = {}

        async def scenario(launcher: CamoucatLauncher) -> None:
            handle = await launcher.launch(options)
            try:
                page = handle.context.pages[-1]
                await page.goto(f"http://127.0.0.1:{site}/")
                answer.update(
                    await page.evaluate(
                        "() => VideoEncoder.isConfigSupported("
                        "{codec: 'avc1.42001E', width: 640, height: 480})"
                    )
                )
            finally:
                await handle.close()

        run(scenario)
        assert answer.get("supported") is True, answer


# ----- D20: submit_on with real Camoucat -----


def _runtime_with_open_profile(tmp_path: Path) -> BrowserRuntime:
    """A BrowserRuntime on its own thread, with profile 1 open on real Camoucat (no proxy)."""
    options = camoucat_options(make_spec(tmp_path), proxies.GEOIP_KNOWN_IP, settings())

    async def prepare() -> PreparedOpen:
        return PreparedOpen(options=options, direct=True)

    runtime = BrowserRuntime(CamoucatLauncher(), concurrency=1, timeout=120)
    runtime.start()
    assert runtime.submit_open(1, "linux-test", prepare) is True
    runtime.wait_running(1, timeout=120)
    return runtime


def test_submit_on_reads_the_title_of_a_page_on_the_running_browser(tmp_path: Path) -> None:
    with page_server() as (site, seen):
        runtime = _runtime_with_open_profile(tmp_path)
        try:

            async def read_title(context: Any) -> str:
                page = context.pages[-1] if context.pages else await context.new_page()
                await page.goto(f"http://127.0.0.1:{site}/d20")
                return await page.title()

            assert runtime.submit_on(1, read_title, timeout=60).result(90) == "Trang thu"
            assert "/d20" in seen
        finally:
            runtime.shutdown(timeout_each=10)


def test_closing_while_an_action_waits_on_a_page_gives_profile_closed(tmp_path: Path) -> None:
    with proxies.black_hole() as hole:
        runtime = _runtime_with_open_profile(tmp_path)
        try:
            started = threading.Event()

            async def hangs(context: Any) -> None:
                started.set()
                await context.pages[-1].goto(f"http://127.0.0.1:{hole}/", timeout=0)

            future = runtime.submit_on(1, hangs, timeout=60)
            assert started.wait(30)
            assert runtime.submit_close(1) is True

            with pytest.raises(ProfileClosed):
                future.result(60)
            deadline = time.monotonic() + 30
            while runtime.status(1) is not None and time.monotonic() < deadline:
                time.sleep(0.1)
            assert runtime.status(1) is None
        finally:
            runtime.shutdown(timeout_each=10)


# ----- D23: SOCKS5 with a password, and the proxy path really taken -----

# Firefox does not send loopback traffic to a proxy unless told to; without this the page loads
# directly and a proxy test proves nothing.
THROUGH_PROXY_FOR_LOOPBACK = {"network.proxy.allow_hijacking_localhost": True}


def proxied_options(tmp_path: Path, proxy: dict) -> dict:
    options = camoucat_options(make_spec(tmp_path, proxy), proxies.GEOIP_KNOWN_IP, settings())
    options["firefox_user_prefs"] = {
        **options.get("firefox_user_prefs", {}),
        **THROUGH_PROXY_FOR_LOOPBACK,
    }
    return options


def load_through(options: dict, url: str) -> str:
    """Open a browser with `options`, load `url`; the page's text, or "ERROR <message>"."""
    result: list[str] = []

    async def scenario(launcher: CamoucatLauncher) -> None:
        handle = await launcher.launch(options)
        try:
            page = handle.context.pages[-1]
            await page.goto(url, timeout=20000)
            result.append(await page.inner_text("body"))
        except Exception as error:
            result.append(f"ERROR {str(error).splitlines()[0]}")
        finally:
            await handle.close()

    run(scenario)
    return result[0]


def test_socks5_with_a_password_loads_through_the_proxy_by_name(tmp_path: Path) -> None:
    connects: list[str] = []
    with page_server() as (site, site_seen), proxies.socks5_proxy(("u21", "p21"), connects) as port:
        proxy = {"server": f"socks5://127.0.0.1:{port}", "username": "u21", "password": "p21"}

        text = load_through(proxied_options(tmp_path, proxy), f"http://localhost:{site}/socks")

    assert text == "Xin chao", text
    assert "/socks" in site_seen
    assert f"domain localhost:{site}" in connects  # the proxy resolves names, not the machine


def test_control_without_the_login_the_same_proxy_refuses(tmp_path: Path) -> None:
    """Shows the page above really went through the proxy: no login, no page."""
    with page_server() as (site, site_seen), proxies.socks5_proxy(("u21", "p21")) as port:
        proxy = {"server": f"socks5://127.0.0.1:{port}"}

        text = load_through(proxied_options(tmp_path, proxy), f"http://localhost:{site}/control")

    assert text.startswith("ERROR"), text
    assert "/control" not in site_seen


def test_http_proxy_with_a_password_loads_through_the_proxy(tmp_path: Path) -> None:
    forwarded: list[str] = []
    with page_server() as (site, _seen), proxies.http_proxy(("u21", "p21"), forwarded) as port:
        proxy = {"server": f"http://127.0.0.1:{port}", "username": "u21", "password": "p21"}

        text = load_through(proxied_options(tmp_path, proxy), f"http://localhost:{site}/http")

    assert text == "Xin chao", text
    assert any("/http" in target for target in forwarded), forwarded
