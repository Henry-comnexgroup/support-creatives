# Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), mcp/bridges.py — chép nguyên văn; phần sửa nằm ở các commit sau.
"""Cầu nối SOCKS5 riêng cho từng tài khoản Muse, chạy ngay trong bộ chạy (runner.py).

Vì sao: proxy nhà cung cấp là SOCKS5 có user:pass, Chrome / Playwright không đăng nhập được kiểu này. Trước 21/12 cả máy dùng
một cầu nối 127.0.0.1:1081 (tools/socks_bridge.py) → mọi nick chung một IP. Giờ dán nguyên dòng host:port:user:pass vào nút Proxy
của nick: bộ chạy mở cầu nối 127.0.0.1:1082, 1083… (không mật khẩu) → đúng cổng đó, mỗi nick một IP. Cầu nối sống cùng tiến trình
bộ chạy (tắt bộ chạy là tắt hết, bật lại tự mở lại theo accounts.json), không để lại tiến trình mồ côi.
"""

from __future__ import annotations

import asyncio
import re
import socket
import threading
import urllib.parse

PORT_FIRST, PORT_LAST = 1082, 1199
SHARED_PORT = 1081  # cầu nối chung của tools/muse_proxy.py, không đụng


def parse_line(s: str) -> dict:
    """Một dòng proxy → {"scheme", "host", "port", "user", "pass"}. Nhận:
    host:port · host:port:user:pass · user:pass@host:port · socks5://user:pass@host:port · http://user:pass@host:port."""
    s = str(s or "").strip()
    scheme = "socks5"
    m = re.match(r"^(socks5h?|socks|http|https)://", s, re.I)
    if m:
        scheme = "http" if m.group(1).lower().startswith("http") else "socks5"
        s = s[m.end() :]
    user = pw = ""
    if "@" in s:
        cred, s = s.rsplit("@", 1)
        user, _, pw = cred.partition(":")
        # tool-muse: dạng URL (app gửi proxies.service.proxy_url) mã hóa ký tự đặc biệt bằng %xx → giải mã
        user, pw = urllib.parse.unquote(user), urllib.parse.unquote(pw)
    parts = s.split(":", 3)
    if len(parts) < 2 or not re.fullmatch(r"[\w.\-]+", parts[0]) or not parts[1].isdigit():
        raise ValueError("Proxy ghi dạng host:port:user:pass (dán nguyên dòng nhà cung cấp gửi) hoặc host:port.")
    host, port = parts[0], int(parts[1])
    if len(parts) == 4 and not user:
        user, pw = parts[2], parts[3]
    elif len(parts) == 3:
        raise ValueError("Dòng proxy thiếu mật khẩu: cần host:port:user:pass.")
    if not 1 <= port <= 65535:
        raise ValueError("Cổng proxy không hợp lệ.")
    return {"scheme": scheme, "host": host, "port": port, "user": user, "pass": pw}


def port_free(port: int) -> bool:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


async def _pipe(r: asyncio.StreamReader, w: asyncio.StreamWriter) -> None:
    try:
        while True:
            data = await r.read(65536)
            if not data:
                break
            w.write(data)
            await w.drain()
    except Exception:  # noqa: BLE001
        pass
    finally:
        try:
            w.close()
        except Exception:  # noqa: BLE001
            pass


async def _read_addr(r: asyncio.StreamReader, head: bytes) -> bytes:
    atyp = head[3]
    if atyp == 1:
        addr = await r.readexactly(4)
    elif atyp == 3:
        ln = await r.readexactly(1)
        addr = ln + await r.readexactly(ln[0])
    elif atyp == 4:
        addr = await r.readexactly(16)
    else:
        raise ValueError("bad atyp")
    return head + addr + await r.readexactly(2)


class BridgePool:
    """Một vòng asyncio ở luồng nền, mỗi cầu nối = một server nghe 127.0.0.1:<port> → upstream SOCKS5 có tài khoản."""

    def __init__(self, log=print) -> None:
        self.log = log
        self.loop = asyncio.new_event_loop()
        self.servers: dict = {}  # port → (server, upstream dict)
        self.errors: dict = {}  # port → lỗi upstream gần nhất (sai mật khẩu, cổng chết…)
        threading.Thread(target=self.loop.run_forever, name="bridges", daemon=True).start()

    def _call(self, coro, timeout: float = 15):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    # ---------------------------------------------------------------- quản lý
    def start(self, port: int, up: dict) -> None:
        """Mở (hoặc mở lại) cầu nối ở port → up. Cổng bị tiến trình khác giữ → OSError."""
        self.stop(port)
        self.errors.pop(port, None)
        cfg = {"host": up["host"], "port": int(up["port"]), "user": up.get("user") or "", "pw": up.get("pass") or ""}

        async def go():
            return await asyncio.start_server(lambda r, w: self._handle(r, w, cfg, port), "127.0.0.1", port)

        srv = self._call(go())
        self.servers[port] = (srv, dict(up))

    def stop(self, port: int) -> None:
        item = self.servers.pop(port, None)
        if not item:
            return

        async def close():
            item[0].close()
            try:
                await asyncio.wait_for(item[0].wait_closed(), 3)
            except Exception:  # noqa: BLE001
                pass

        try:
            self._call(close(), 6)
        except Exception:  # noqa: BLE001
            pass

    def running(self, port: int) -> bool:
        return port in self.servers

    def free_port(self, taken=()) -> int:
        for p in range(PORT_FIRST, PORT_LAST + 1):
            if p in self.servers or p in taken:
                continue
            if port_free(p):
                return p
        raise RuntimeError(f"Hết cổng cầu nối trống ({PORT_FIRST}-{PORT_LAST}).")

    # ---------------------------------------------------------------- SOCKS5
    async def _handle(self, cr, cw, cfg: dict, port: int) -> None:
        uw = None
        try:
            ver, n = await cr.readexactly(2)
            await cr.readexactly(n)
            if ver != 5:
                cw.close()
                return
            cw.write(b"\x05\x00")
            await cw.drain()
            req = await _read_addr(cr, await cr.readexactly(4))
            ur, uw = await asyncio.wait_for(asyncio.open_connection(cfg["host"], cfg["port"]), 20)
            if cfg["user"]:
                uw.write(b"\x05\x01\x02")
                await uw.drain()
                if (await ur.readexactly(2))[1] != 2:
                    raise ConnectionError("proxy không nhận đăng nhập user/pass")
                u, p = cfg["user"].encode(), cfg["pw"].encode()
                uw.write(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
                await uw.drain()
                if (await ur.readexactly(2))[1] != 0:
                    raise ConnectionError("proxy báo sai user / mật khẩu")
            else:
                uw.write(b"\x05\x01\x00")
                await uw.drain()
                await ur.readexactly(2)
            uw.write(req)
            await uw.drain()
            reply = await _read_addr(ur, await ur.readexactly(4))
            cw.write(reply)
            await cw.drain()
            if reply[1] != 0:
                cw.close()
                uw.close()
                return
            self.errors.pop(port, None)
            await asyncio.gather(_pipe(cr, uw), _pipe(ur, cw))
        except Exception as e:  # noqa: BLE001
            msg = str(e) or e.__class__.__name__
            if "user" in msg or "proxy" in msg or isinstance(e, (OSError, asyncio.TimeoutError)):
                if self.errors.get(port) != msg:
                    self.log(f"cầu nối 127.0.0.1:{port} → {cfg['host']}:{cfg['port']} lỗi: {msg}")
                self.errors[port] = msg
            try:
                cw.write(b"\x05\x01\x00\x01\x00\x00\x00\x00\x00\x00")
                cw.close()
            except Exception:  # noqa: BLE001
                pass
            if uw is not None:
                try:
                    uw.close()
                except Exception:  # noqa: BLE001
                    pass
