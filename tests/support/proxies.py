"""Throwaway servers for proxy tests: an IP echo service, an HTTP proxy and a SOCKS5 proxy.

Standard library only, bound to 127.0.0.1 on a free port, each in a daemon thread, so the
tests run on Windows and inside the container with --network none.
"""

import base64
import contextlib
import http.client
import json
import socket
import socketserver
import struct
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

FAKE_EXIT_IP = "203.0.113.7"  # TEST-NET-3
GEOIP_KNOWN_IP = "8.8.8.8"  # in Camoucat's GeoIP database; TEST-NET-3 is not


class _Quiet:
    def log_message(self, *args: object) -> None:  # keep test output clean
        pass


class _IpHandler(_Quiet, BaseHTTPRequestHandler):
    exit_ip = FAKE_EXIT_IP

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/slow":
            time.sleep(3)
        if path == "/500":
            self._reply(500, b"boom", "text/plain")
        elif path == "/text":
            self._reply(200, self.exit_ip.encode(), "text/plain")
        elif path == "/broken":
            self._reply(200, b"<html>not an ip</html>", "text/html")
        else:
            self._reply(200, json.dumps({"ip": self.exit_ip}).encode(), "application/json")

    def _reply(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def _http_proxy_handler(
    credentials: tuple[str, str] | None, seen: list[str] | None
) -> type[BaseHTTPRequestHandler]:
    expected = (
        "Basic " + base64.b64encode(f"{credentials[0]}:{credentials[1]}".encode()).decode()
        if credentials
        else None
    )

    class Handler(_Quiet, BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if expected and self.headers.get("Proxy-Authorization") != expected:
                self.send_response(407)
                self.send_header("Proxy-Authenticate", 'Basic realm="test"')
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if seen is not None:
                seen.append(self.path)
            target = urlsplit(self.path)  # absolute-form request line from the client
            upstream = http.client.HTTPConnection(target.hostname, target.port, timeout=5)
            upstream.request("GET", target.path or "/")
            answer = upstream.getresponse()
            body = answer.read()
            self.send_response(answer.status)
            self.send_header("Content-Type", answer.getheader("Content-Type", "text/plain"))
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            upstream.close()

    return Handler


def _relay(a: socket.socket, b: socket.socket) -> None:
    def pump(src: socket.socket, dst: socket.socket) -> None:
        with contextlib.suppress(OSError):
            while data := src.recv(65536):
                dst.sendall(data)
        with contextlib.suppress(OSError):
            dst.shutdown(socket.SHUT_WR)

    other = threading.Thread(target=pump, args=(b, a), daemon=True)
    other.start()
    pump(a, b)
    other.join(timeout=5)


def _socks_handler(
    credentials: tuple[str, str] | None, seen: list[str] | None = None
) -> type[socketserver.BaseRequestHandler]:
    class Handler(socketserver.BaseRequestHandler):
        def _read(self, n: int) -> bytes:
            data = b""
            while len(data) < n:
                chunk = self.request.recv(n - len(data))
                if not chunk:
                    raise ConnectionError("client went away")
                data += chunk
            return data

        def handle(self) -> None:
            with contextlib.suppress(ConnectionError, OSError):
                self._serve()

        def _serve(self) -> None:
            version, count = self._read(2)
            methods = self._read(count)
            wanted = 0x02 if credentials else 0x00
            if version != 5 or wanted not in methods:
                self.request.sendall(b"\x05\xff")
                return
            self.request.sendall(bytes([5, wanted]))
            if credentials:
                _ver, ulen = self._read(2)
                user = self._read(ulen).decode()
                (plen,) = self._read(1)
                password = self._read(plen).decode()
                ok = (user, password) == credentials
                self.request.sendall(b"\x01\x00" if ok else b"\x01\x01")
                if not ok:
                    return
            _ver, command, _rsv, atyp = self._read(4)
            if atyp == 1:
                host = socket.inet_ntoa(self._read(4))
            elif atyp == 3:
                (length,) = self._read(1)
                host = self._read(length).decode()
            else:
                host = socket.inet_ntop(socket.AF_INET6, self._read(16))
            (port,) = struct.unpack("!H", self._read(2))
            if seen is not None:  # how the client named the target: domain (atyp 3) or address
                seen.append(f"{'domain' if atyp == 3 else 'address'} {host}:{port}")
            if command != 1:
                self.request.sendall(b"\x05\x07\x00\x01" + b"\x00" * 6)
                return
            upstream = socket.create_connection((host, port), timeout=5)
            self.request.sendall(
                b"\x05\x00\x00\x01" + socket.inet_aton("127.0.0.1") + struct.pack("!H", 0)
            )
            _relay(self.request, upstream)
            upstream.close()

    return Handler


class _ThreadingTCP(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


@contextlib.contextmanager
def _serving(server: socketserver.BaseServer) -> Iterator[int]:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server.server_address[1]  # type: ignore[index]
    finally:
        server.shutdown()
        server.server_close()


def ip_echo_server(ip: str = FAKE_EXIT_IP) -> contextlib.AbstractContextManager[int]:
    """Answers every IP check with `ip` (geoip needs one the database knows: GEOIP_KNOWN_IP)."""
    handler = type("Handler", (_IpHandler,), {"exit_ip": ip})
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    server.daemon_threads = True
    return _serving(server)


def http_proxy(
    credentials: tuple[str, str] | None = None,
    seen: list[str] | None = None,
) -> contextlib.AbstractContextManager[int]:
    """`seen`, if given, collects the request target of every request the proxy forwards."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), _http_proxy_handler(credentials, seen))
    server.daemon_threads = True
    return _serving(server)


def socks5_proxy(
    credentials: tuple[str, str] | None = None,
    seen: list[str] | None = None,
) -> contextlib.AbstractContextManager[int]:
    """A SOCKS5 proxy (CONNECT only); `credentials` makes it require that login (RFC 1929).
    `seen` collects each CONNECT target as "domain host:port" or "address ip:port"."""
    return _serving(_ThreadingTCP(("127.0.0.1", 0), _socks_handler(credentials, seen)))


@contextlib.contextmanager
def black_hole() -> Iterator[int]:
    """Accepts connections and never answers: for timeouts."""
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(16)
    held: list[socket.socket] = []
    stop = threading.Event()

    def accept() -> None:
        listener.settimeout(0.2)
        while not stop.is_set():
            with contextlib.suppress(OSError):
                connection, _ = listener.accept()
                held.append(connection)

    thread = threading.Thread(target=accept, daemon=True)
    thread.start()
    try:
        yield listener.getsockname()[1]
    finally:
        stop.set()
        thread.join(timeout=2)
        for connection in held:
            connection.close()
        listener.close()


def closed_port() -> int:
    """A port nothing listens on (connections are refused)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]
