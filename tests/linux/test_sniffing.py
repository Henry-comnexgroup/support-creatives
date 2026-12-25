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
from websockets.exceptions import ConnectionClosed
from websockets.sync.server import ServerConnection, serve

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
WS_POPUP = b"""<!doctype html><p>ws popup</p><script>
const port = new URLSearchParams(location.search).get('ws');
const s = new WebSocket('ws://127.0.0.1:' + port + '/');
s.onopen = () => s.send('pop');
</script>"""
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
        elif self.path.startswith("/wspopup"):
            self._send(200, WS_POPUP, "text/html")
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


# ----- WebSocket frames (D25) -----

# installed on the page after each navigation: window.openWs(url) resolves with an open socket
OPEN_WS = """() => {
  window.openWs = (url) => new Promise((ok, bad) => {
    const s = new WebSocket(url);
    s.binaryType = 'arraybuffer';
    s.onopen = () => ok(s);
    s.onerror = () => bad(new Error('cannot open ' + url));
  });
  window.reply = (s) =>
    new Promise((ok) => s.addEventListener('message', (e) => ok(e.data), {once: true}));
}"""
EARLY = """async (url) => { window.early = await window.openWs(url); }"""
TALK = """async ([url, big]) => {
  const b = await window.openWs(url);
  let r = window.reply(b); b.send('hi'); await r;
  r = window.reply(b); b.send(new Uint8Array([0, 255, 1, 2])); await r;
  r = window.reply(b); b.send('z'.repeat(big)); await r;
  r = window.reply(window.early); window.early.send('a-hi'); await r;
  const closed = new Promise((ok) => b.addEventListener('close', ok, {once: true}));
  b.send('close-me'); await closed;
}"""
LATE = """async (url) => { const s = await window.openWs(url); s.send('late'); }"""
BURST = """async ([url, perTick, ticks]) => {
  const s = await window.openWs(url);
  const total = perTick * ticks;
  let got = 0;
  const done = new Promise((ok) => { s.onmessage = () => { if (++got === total) ok(); }; });
  const t0 = performance.now();
  for (let i = 0; i < ticks; i++) {
    for (let j = 0; j < perTick; j++) s.send('m' + i + '-' + j);
    await new Promise((ok) => setTimeout(ok, 100));
  }
  await done;
  const ms = performance.now() - t0;
  s.close();
  return ms;
}"""
IN_WORKER = """(url) => new Promise((ok, bad) => {
  const code = `const s = new WebSocket(${JSON.stringify(url)});
    s.onopen = () => s.send('from-worker');
    s.onmessage = (e) => { postMessage(e.data); s.close(); };
    s.onerror = () => postMessage('error');`;
  const w = new Worker(URL.createObjectURL(new Blob([code], {type: 'text/javascript'})));
  w.onmessage = (e) => ok(e.data);
  w.onerror = (e) => bad(new Error(e.message));
})"""


def _echo(conn: ServerConnection) -> None:
    """Text comes back as `echo:<text>`, binary as it is; `close-me` closes the connection."""
    with contextlib.suppress(ConnectionClosed):
        for message in conn:
            if message == "close-me":
                conn.close()
                return
            conn.send(message if isinstance(message, bytes) else f"echo:{message}")


@contextlib.contextmanager
def ws_site() -> Iterator[str]:
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen()
    server = serve(_echo, sock=sock, compression=None)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"ws://127.0.0.1:{sock.getsockname()[1]}/"
    finally:
        server.shutdown()


def _options(tmp_path: Path) -> object:
    spec = FakeLaunchSpec(
        fingerprint=fingerprint.unpack(fingerprint.pack(fingerprint.generate("windows"))),
        data_dir=tmp_path / "profile",
    )
    return camoucat_options(
        spec, proxies.GEOIP_KNOWN_IP, Settings(_env_file=None, env="test", browser_headed=False)
    )


def _session(out: Path, **over: int) -> SniffSession:
    args = {"max_body_bytes": 4096, "max_file_bytes": 50_000_000, "queue_max": 1000}
    args.update(over)
    return SniffSession(out, profile_id=1, profile_name="linux", started_by="test", **args)


def _lines(out: Path) -> list[dict]:
    return [json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()]


def _frames_by_socket(lines: list[dict]) -> dict[int, list[dict]]:
    out: dict[int, list[dict]] = {}
    for line in lines:
        if line["type"] in ("ws_frame", "ws_close", "ws_error"):
            out.setdefault(line["ws_id"], []).append(line)
    return out


def test_records_websocket_frames_only_of_sockets_opened_while_recording(tmp_path: Path) -> None:
    out = tmp_path / "sniff.jsonl"
    with site() as (port, _seen), ws_site() as ws_url:
        base = f"http://127.0.0.1:{port}"

        async def scenario() -> None:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(_options(tmp_path))
                try:
                    page = handle.context.pages[-1]
                    await page.goto(f"{base}/main")
                    await page.evaluate(OPEN_WS)
                    reported = asyncio.Event()
                    page.on("websocket", lambda _ws: reported.set())
                    await page.evaluate(EARLY, ws_url)
                    # Playwright reports a socket a moment after the page sees it open: only one
                    # reported before the start counts as opened before the start
                    await asyncio.wait_for(reported.wait(), 10)
                    session = _session(out, max_body_bytes=1000)
                    await session.start(handle.context)
                    await page.evaluate(TALK, [ws_url, 1500])
                    await page.evaluate(
                        """(port) => {
                          const link = document.createElement('a');
                          link.id = 'wspop';
                          link.target = '_blank';
                          link.href = '/wspopup?ws=' + port;
                          link.textContent = 'ws popup';
                          document.body.appendChild(link);
                        }""",
                        ws_url.rsplit(":", 1)[1].strip("/"),
                    )
                    async with handle.context.expect_page() as opened:
                        await page.click("#wspop")  # a real click: a script cannot open popups
                    await (await opened.value).wait_for_load_state()
                    await asyncio.sleep(1.5)  # the popup's frame and its echo
                    await session.stop("user")
                    await page.evaluate(LATE, ws_url)
                    await asyncio.sleep(0.5)
                finally:
                    await handle.close()
            finally:
                await launcher.stop()

        asyncio.run(scenario())

    lines = _lines(out)
    end = lines[-1]
    assert lines[0]["version"] == 2 and end["type"] == "end" and end["dropped"] == 0
    opened = {x["id"]: x for x in lines if x.get("resource_type") == "websocket"}
    by_socket = _frames_by_socket(lines)
    assert set(by_socket) <= set(opened), (by_socket, opened)  # every frame follows its open line

    talk = next(v for v in by_socket.values() if any(f.get("payload") == "hi" for f in v))
    seen = [(f["type"], f.get("direction"), f.get("payload_encoding")) for f in talk]
    assert seen == [
        ("ws_frame", "sent", "text"),
        ("ws_frame", "received", "text"),
        ("ws_frame", "sent", "base64"),
        ("ws_frame", "received", "base64"),
        ("ws_frame", "sent", "text"),
        ("ws_frame", "received", "text"),
        ("ws_frame", "sent", "text"),
        ("ws_close", None, None),
    ], talk
    hi, echo, binary, binary_back, big, big_back, bye, _closed = talk
    assert hi["payload"] == "hi" and echo["payload"] == "echo:hi"
    assert (
        base64.b64decode(binary["payload"])
        == bytes([0, 255, 1, 2])
        == base64.b64decode(binary_back["payload"])
    )
    assert binary["payload_size"] == 4 and not binary["payload_truncated"]
    assert big["payload"] == "z" * 1000 and big["payload_truncated"] and big["payload_size"] == 1500
    assert big_back["payload_truncated"] and big_back["payload_size"] == 1505
    assert bye["payload"] == "close-me"

    payloads = [f.get("payload") for v in by_socket.values() for f in v]
    assert "a-hi" not in payloads and "echo:a-hi" not in payloads  # opened before the start
    assert "late" not in payloads and "echo:late" not in payloads  # after the stop
    assert "pop" in payloads and "echo:pop" in payloads  # a popup opened while recording
    assert end["ws_frames"] == sum(1 for x in lines if x["type"] == "ws_frame")


def test_a_busy_websocket_does_not_slow_the_page(tmp_path: Path) -> None:
    out = tmp_path / "sniff.jsonl"
    per_tick, ticks = 50, 100  # 500 frames a second for 10 seconds, each echoed

    with site() as (port, _seen), ws_site() as ws_url:

        async def scenario() -> tuple[float, float, bool]:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(_options(tmp_path))
                try:
                    page = handle.context.pages[-1]
                    await page.goto(f"http://127.0.0.1:{port}/main")
                    await page.evaluate(OPEN_WS)
                    baseline = await page.evaluate(BURST, [ws_url, per_tick, ticks])
                    session = _session(out, queue_max=2000)
                    await session.start(handle.context)
                    recorded = await page.evaluate(BURST, [ws_url, per_tick, ticks])
                    await asyncio.sleep(1)
                    await session.stop("user")
                    alive = await page.evaluate("1 + 1") == 2
                    return baseline, recorded, alive
                finally:
                    await handle.close()
            finally:
                await launcher.stop()

        baseline, recorded, alive = asyncio.run(scenario())

    end = _lines(out)[-1]
    print(
        f"burst: baseline {baseline:.0f} ms, recording {recorded:.0f} ms, "
        f"ws_frames {end['ws_frames']}, dropped {end['dropped']}"
    )
    assert alive
    assert recorded < 2 * baseline, (baseline, recorded)
    assert end["ws_frames"] + end["dropped"] >= 2 * per_tick * ticks


def test_websocket_of_a_worker(tmp_path: Path) -> None:
    """What Firefox reports for a WebSocket opened inside a dedicated worker (Camoucat 0.5.12: its
    frames are recorded, unlike a worker's `fetch`). A skip means that changed."""
    out = tmp_path / "sniff.jsonl"
    with site() as (port, _seen), ws_site() as ws_url:

        async def scenario() -> str:
            launcher = CamoucatLauncher()
            await launcher.start()
            try:
                handle = await launcher.launch(_options(tmp_path))
                try:
                    page = handle.context.pages[-1]
                    await page.goto(f"http://127.0.0.1:{port}/main")
                    session = _session(out)
                    await session.start(handle.context)
                    answer = await page.evaluate(IN_WORKER, ws_url)
                    await asyncio.sleep(1)
                    await session.stop("user")
                    return answer
                finally:
                    await handle.close()
            finally:
                await launcher.stop()

        answer = asyncio.run(scenario())

    assert answer == "echo:from-worker"  # the worker really talked to the server
    payloads = [x.get("payload") for x in _lines(out) if x["type"] == "ws_frame"]
    if "from-worker" not in payloads:
        pytest.skip("Firefox does not report a worker's WebSocket: no frames in the file")
    assert "echo:from-worker" in payloads
