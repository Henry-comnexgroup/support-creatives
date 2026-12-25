"""API HTTP của tool-muse (SPEC-tool-muse.md, "API"). Giữ ThreadingHTTPServer và cách gửi tệp có Range của mcp/runner.py gốc.

An toàn: mọi request cần "Authorization: Bearer <SC_TOOL_MUSE_TOKEN>"; Host chỉ nhận tên service compose (tool-muse),
localhost, 127.0.0.1; request có Origin (từ trang web) bị từ chối. Trong compose không mở cổng ra máy.
"""

from __future__ import annotations

import hmac
import json
import os
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .redact import redact
from .runner import AccountRestingError, NotFoundError, Runner

VERSION = "0.1.0"
ALLOWED_HOSTS = ("tool-muse", "localhost", "127.0.0.1")
MAX_BODY = 256 * 1024 * 1024  # 9 ảnh lớn dạng data URL
ACCOUNT_RE = re.compile(r"^/accounts/([^/]+)$")
ACCOUNT_CHECK_RE = re.compile(r"^/accounts/([^/]+)/check$")
JOB_RE = re.compile(r"^/jobs/([^/]+)/(video|file|ack|cancel)$")


class ApiError(Exception):
    def __init__(self, code: int, message: str, extra: dict | None = None) -> None:
        super().__init__(message)
        self.code, self.extra = code, extra or {}


def make_handler(runner: Runner, token: str, health: dict):
    expected = f"Bearer {token}".encode()

    class Handler(BaseHTTPRequestHandler):
        server_version = "tool-muse/" + VERSION

        def log_message(self, *a):
            pass

        # ---------------------------------------------------------- trả lời
        def _json(self, code: int, obj) -> None:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: str, ctype: str) -> None:
            """Gửi tệp, có hỗ trợ Range (thẻ <video> tua được). Từ mcp/runner.py gốc."""
            size = os.path.getsize(path)
            start, end = 0, size - 1
            m = re.match(r"bytes=(\d*)-(\d*)$", (self.headers.get("Range") or "").strip())
            if m and (m.group(1) or m.group(2)):
                if m.group(1):
                    start = int(m.group(1))
                    end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
                else:
                    start = max(0, size - int(m.group(2)))
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.end_headers()
                    return
                self.send_response(206)
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            else:
                self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(end - start + 1))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            with open(path, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    chunk = fh.read(min(1 << 20, left))
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        return
                    left -= len(chunk)

        # ---------------------------------------------------------- kiểm request
        def _guard(self, with_body: bool) -> None:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            if host not in ALLOWED_HOSTS:
                raise ApiError(403, "Host không được phép.")
            if self.headers.get("Origin"):
                raise ApiError(403, "Không nhận request từ trang web.")
            given = (self.headers.get("Authorization") or "").encode()
            if not hmac.compare_digest(given, expected):
                raise ApiError(401, "Thiếu hoặc sai token (SC_TOOL_MUSE_TOKEN).")
            if with_body and "application/json" not in (self.headers.get("Content-Type") or "").lower():
                raise ApiError(415, "Cần Content-Type: application/json.")

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ApiError(413, "Request quá lớn.")
            if not n:
                return {}
            try:
                data = json.loads(self.rfile.read(n).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise ApiError(400, "Thân request không phải JSON.") from None
            if not isinstance(data, dict):
                raise ApiError(400, "Thân request phải là một object JSON.")
            return data

        def _handle(self, method: str) -> None:
            try:
                self._guard(with_body=method in ("POST", "PUT"))
                self._route(method)
            except ApiError as e:
                self._json(e.code, {"error": str(e), **e.extra})
            except AccountRestingError as e:
                self._json(409, e.info)
            except NotFoundError as e:
                self._json(404, {"error": str(e)})
            except ValueError as e:
                self._json(400, {"error": redact(e)})
            except Exception as e:  # noqa: BLE001 — trả 500 có lý do đã cắt bí mật, không làm chết luồng phục vụ
                runner.log("API lỗi:", method, self.path, type(e).__name__, e)
                self._json(500, {"error": redact(e)[:300] or type(e).__name__})

        # ---------------------------------------------------------- định tuyến
        def _route(self, method: str) -> None:
            url = urllib.parse.urlparse(self.path)
            path, query = url.path.rstrip("/") or "/", urllib.parse.parse_qs(url.query)
            if method == "GET" and path == "/health":
                return self._json(200, health)
            if method == "GET" and path == "/jobs":
                ids = [i for i in ",".join(query.get("ids") or []).split(",") if i]
                return self._json(200, runner.list_jobs(ids))
            if method == "POST" and path == "/jobs":
                return self._json(200, {"id": runner.add_job(self._body())})
            if m := ACCOUNT_CHECK_RE.match(path):
                if method != "POST":
                    raise ApiError(405, "Chỉ nhận POST.")
                return self._json(200, runner.check_account(m.group(1)))
            if m := ACCOUNT_RE.match(path):
                if method == "PUT":
                    return self._json(200, runner.upsert_account(m.group(1), self._body()))
                if method == "GET":
                    return self._json(200, runner.account_view(m.group(1)))
                raise ApiError(405, "Chỉ nhận GET hoặc PUT.")
            if m := JOB_RE.match(path):
                jid, action = m.groups()
                if action == "video" and method == "GET":
                    return self._send_file(runner.video_path(jid), "video/mp4")
                if action == "file" and method == "GET":  # D36: video hoặc ảnh, kèm đúng Content-Type
                    return self._send_file(*runner.result_file(jid))
                if action == "ack" and method == "POST":
                    runner.ack(jid)
                    return self._json(200, {"ok": True})
                if action == "cancel" and method == "POST":
                    runner.cancel(jid)
                    return self._json(200, {"ok": True})
                raise ApiError(405, "Sai phương thức.")
            raise ApiError(404, "Không có đường dẫn này.")

        def do_GET(self):
            self._handle("GET")

        def do_POST(self):
            self._handle("POST")

        def do_PUT(self):
            self._handle("PUT")

    return Handler


def make_server(runner: Runner, token: str, host: str, port: int, health: dict) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), make_handler(runner, token, health))
    server.daemon_threads = True
    return server


def serve(cfg) -> None:
    """python -m tool_muse serve: engine Muse thật, bộ chạy nền, API."""
    from .engine.muse import MuseEngine

    engine = MuseEngine(cfg.engine_cfg(), None)
    runner = Runner(engine, home=cfg.data_dir)
    health = {"version": VERSION, "museOk": True, "browser": engine.browser, "parallel": cfg.parallel}
    server = make_server(runner, cfg.token, cfg.host, cfg.port, health)
    runner.start()
    runner.log(f"API http://{cfg.host}:{cfg.port} · trình duyệt {engine.browser} · dữ liệu {cfg.data_dir}")
    try:
        server.serve_forever()
    finally:
        runner.stop()
        server.server_close()
