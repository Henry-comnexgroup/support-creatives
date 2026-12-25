"""SniffSession against real Camoucat inside the test image (no network: only 127.0.0.1)."""

import asyncio
import base64
import contextlib
import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from app.config import Settings
from app.modules.browser_runtime.launcher import CamoucatLauncher
from app.modules.browser_runtime.options import camoucat_options
from app.modules.profiles import fingerprint
from app.modules.sniffing.session import SniffSession
from tests.support import proxies
from tests.support.browser import FakeLaunchSpec

pytestmark = pytest.mark.linux

PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)
MAIN = b"<!doctype html><title>Main</title><p>main</p>"
POPUP = b"<!doctype html><p>popup</p><script>fetch('/json?from=popup')</script>"
SCRIPT = """async (CLOSED) => {
  await fetch('/api/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
                             body: JSON.stringify({user: 'a', pass: 'b'})});
  await fetch('/redir');
  await fetch(CLOSED, {mode: 'no-cors'}).catch(() => {});
  await new Promise((done) => {
    const img = new Image();
    img.onload = img.onerror = done;
    img.src = '/pic.png';
  });
}"""
LINK = """() => {
  const link = document.createElement('a');
  link.id = 'pop';
  link.target = '_blank';
  link.href = '/popup';
  link.textContent = 'popup';
  document.body.appendChild(link);
}"""


class _Handler(BaseHTTPRequestHandler):
    seen: list[str]

    def _send(self, code: int, body: bytes, kind: str, headers: tuple = ()) -> None:
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        for key, value in headers:
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self.seen.append(self.path)
        if self.path.startswith("/pic.png"):
            self._send(200, PNG, "image/png")
        elif self.path.startswith("/redir"):
            self._send(302, b"moved", "text/plain", (("Location", "/json?after=redirect"),))
        elif self.path.startswith("/json"):
            self._send(200, b'{"ok": true}', "application/json", (("Set-Cookie", "srv=1; Path=/"),))
        elif self.path.startswith("/popup"):
            self._send(200, POPUP, "text/html")
        else:
            self._send(200, MAIN, "text/html")

    def do_POST(self) -> None:
        self.seen.append(self.path)
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self._send(200, json.dumps({"echo": json.loads(data)}).encode(), "application/json")

    def log_message(self, *args: object) -> None:
        pass


@contextlib.contextmanager
def site() -> Iterator[tuple[int, list[str]]]:
    seen: list[str] = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), type("H", (_Handler,), {"seen": seen}))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1], seen
    finally:
        server.shutdown()
        server.server_close()


def test_records_a_real_session_and_only_between_start_and_stop(tmp_path: Path) -> None:
    spec = FakeLaunchSpec(
        fingerprint=fingerprint.unpack(fingerprint.pack(fingerprint.generate("windows"))),
        data_dir=tmp_path / "profile",
    )
    options = camoucat_options(
        spec, proxies.GEOIP_KNOWN_IP, Settings(_env_file=None, env="test", browser_headed=False)
    )
    out = tmp_path / "sniff.jsonl"

    with site() as (port, seen):
        base = f"http://127.0.0.1:{port}"
        with socket.socket() as probe:  # a port nobody listens on (port 1 is blocked by Firefox)
            probe.bind(("127.0.0.1", 0))
            closed = f"http://127.0.0.1:{probe.getsockname()[1]}/closed"

        async def scenario() -> None:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(options)
                try:
                    page = handle.context.pages[-1]
                    await page.goto(f"{base}/before")
                    session = SniffSession(
                        out,
                        profile_id=1,
                        profile_name="linux",
                        started_by="test",
                        max_body_bytes=4096,
                        max_file_bytes=50_000_000,
                        queue_max=1000,
                    )
                    await session.start(handle.context)
                    await page.goto(f"{base}/main")
                    await page.evaluate(SCRIPT, closed)
                    await page.evaluate(LINK)
                    async with handle.context.expect_page() as opened:
                        await page.click("#pop")  # a real click: a script cannot open popups
                    await (await opened.value).wait_for_load_state()
                    await asyncio.sleep(1)  # the popup's own fetch
                    await session.stop("user")
                    await page.goto(f"{base}/after")
                finally:
                    await handle.close()
            finally:
                await launcher.stop()

        asyncio.run(scenario())

    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["type"] == "meta" and lines[-1]["type"] == "end"
    assert lines[-1]["reason"] == "user" and lines[-1]["dropped"] == 0
    found = {x["url"].replace(base, ""): x for x in lines if x["type"] == "entry"}

    assert "/before" not in found and "/after" not in found  # outside start..stop
    assert "/before" in seen and "/after" in seen  # ...though the site did get them

    login = found["/api/login"]
    assert login["method"] == "POST" and login["resource_type"] == "fetch"
    assert json.loads(login["request"]["post_data"]) == {"user": "a", "pass": "b"}
    assert login["request"]["headers"]["content-type"] == "application/json"
    assert login["response"]["status"] == 200
    assert json.loads(login["response"]["body"]) == {"echo": {"user": "a", "pass": "b"}}

    image = found["/pic.png"]["response"]
    assert image["mime"] == "image/png" and image["body"] is None
    assert image["body_encoding"] == "omitted" and image["body_size"] == len(PNG)

    redirect = found["/redir"]
    assert redirect["response"]["status"] == 302 and redirect["response"]["body"] is None
    after = found["/json?after=redirect"]
    assert after["redirected_from"] == redirect["id"]
    assert after["response"]["headers"]["set-cookie"] == "srv=1; Path=/"

    refused = next((x for x in lines if x.get("url") == closed), None)
    assert refused is not None, [x.get("url") for x in lines]
    assert refused["response"] is None and "CONNECTION_REFUSED" in refused["failure"]

    assert "/json?from=popup" in found, (sorted(found), seen)
    popup = found["/json?from=popup"]  # fetched by a window opened during the recording
    assert popup["response"]["body"] == '{"ok": true}'
    assert "/popup" in found


def test_closing_the_real_browser_while_recording_ends_the_file(tmp_path: Path) -> None:
    spec = FakeLaunchSpec(
        fingerprint=fingerprint.unpack(fingerprint.pack(fingerprint.generate("windows"))),
        data_dir=tmp_path / "profile",
    )
    options = camoucat_options(
        spec, proxies.GEOIP_KNOWN_IP, Settings(_env_file=None, env="test", browser_headed=False)
    )
    out = tmp_path / "sniff.jsonl"

    with site() as (port, _seen):

        async def scenario() -> None:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(options)
                session = SniffSession(
                    out,
                    profile_id=1,
                    profile_name="linux",
                    started_by="test",
                    max_body_bytes=4096,
                    max_file_bytes=50_000_000,
                    queue_max=1000,
                )
                stopped: list[asyncio.Task] = []
                await session.start(handle.context)
                handle.on_closed(
                    lambda: stopped.append(asyncio.ensure_future(session.stop("browser-closed")))
                )
                await handle.context.pages[-1].goto(f"http://127.0.0.1:{port}/main")
                await handle.close()
                await asyncio.wait_for(asyncio.gather(*stopped), 15)
            finally:
                await launcher.stop()

        asyncio.run(scenario())

    lines = [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]
    assert lines[-1]["type"] == "end" and lines[-1]["reason"] == "browser-closed"
    assert any(x.get("url", "").endswith("/main") for x in lines)
