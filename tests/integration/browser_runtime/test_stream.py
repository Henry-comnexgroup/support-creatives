"""D37: /browser/{id}/stream carries noVNC's bytes to x11vnc, and checks who asks before it accepts.

AuthMiddleware lets WebSocket scopes through, so these tests are what keeps the stream behind the
login. x11vnc is a local TCP server that greets like RFB and echoes.
"""

import logging
import socketserver
import threading
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.conftest import create_user, login_as

GREETING = b"RFB 003.008\n"
ORIGIN = {"origin": "http://testserver"}


class _Echo(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.sendall(GREETING)
        while data := self.request.recv(4096):
            self.request.sendall(b"echo:" + data)


@pytest.fixture
def vnc_port() -> Iterator[int]:
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _Echo)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


@pytest.fixture
def streaming(app: FastAPI, vnc_port: int) -> FastAPI:
    """Profile 1 has a stream browser whose x11vnc is the echo server; profile 2 has none."""
    app.state.browser_runtime = SimpleNamespace(
        stream_port=lambda profile_id: vnc_port if profile_id == 1 else None
    )
    return app


def refused_code(client: TestClient, url: str, headers: dict | None = None) -> int:
    with (
        pytest.raises(WebSocketDisconnect) as refused,
        client.websocket_connect(url, headers=headers or ORIGIN),
    ):
        pass
    return refused.value.code


def test_bytes_go_both_ways_between_novnc_and_x11vnc(
    streaming: FastAPI, client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    with (
        caplog.at_level(logging.INFO),
        client.websocket_connect(
            "/browser/1/stream", headers=ORIGIN, subprotocols=["binary"]
        ) as socket,
    ):
        assert socket.accepted_subprotocol == "binary"
        assert socket.receive_bytes() == GREETING
        socket.send_bytes(b"\x01\x02key")
        assert socket.receive_bytes() == b"echo:\x01\x02key"

    assert "Stream of profile 1 opened by user" in caplog.text
    assert "key" not in caplog.text  # what goes through is never logged


def test_without_a_login_the_stream_is_refused(streaming: FastAPI, anon_client: TestClient) -> None:
    assert refused_code(anon_client, "/browser/1/stream") == 4401


def test_a_user_who_must_change_the_password_is_refused(streaming: FastAPI) -> None:
    admin = create_user(streaming, roles=("admin",), must_change_password=True)
    with TestClient(streaming) as client:
        login_as(streaming, client, admin)
        assert refused_code(client, "/browser/1/stream") == 4401


def test_without_browser_run_the_stream_is_refused(streaming: FastAPI, client_as) -> None:
    member = create_user(streaming)  # members do not hold browser.run (D27)

    assert refused_code(client_as(member), "/browser/1/stream") == 4403


@pytest.mark.parametrize(
    "headers",
    [{"origin": "http://evil.example"}, {"origin": "http://testserver.evil.example"}, {}],
)
def test_another_origin_or_none_is_refused(
    streaming: FastAPI, client: TestClient, headers: dict
) -> None:
    assert refused_code(client, "/browser/1/stream", headers or {"x-none": "1"}) == 4403


def test_a_profile_with_no_stream_is_refused(streaming: FastAPI, client: TestClient) -> None:
    assert refused_code(client, "/browser/2/stream") == 4404


def test_with_no_runtime_at_all_the_stream_is_refused(app: FastAPI, client: TestClient) -> None:
    assert refused_code(client, "/browser/1/stream") == 4404
