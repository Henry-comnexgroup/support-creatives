"""D37: a real Xvfb and x11vnc (Docker test image): the screen answers the RFB greeting."""

import socket
import struct

import pytest

from app.modules.browser_runtime.display import STREAM_SCREEN, StreamDisplays

pytestmark = pytest.mark.linux


def test_a_stream_screen_serves_rfb_at_full_hd_and_stops_cleanly() -> None:
    displays = StreamDisplays()
    screen = displays.start(1)
    port = displays.port(1)
    try:
        assert screen.startswith(":") and port is not None
        with socket.create_connection(("127.0.0.1", port), 5) as rfb:
            assert rfb.recv(12).startswith(b"RFB 003.")
            rfb.sendall(b"RFB 003.008\n")
            count = rfb.recv(1)[0]
            assert 1 in rfb.recv(count)  # "None": the app's WebSocket is the only door
            rfb.sendall(b"\x01")
            assert struct.unpack(">I", rfb.recv(4))[0] == 0
            rfb.sendall(b"\x01")
            assert struct.unpack(">HH", rfb.recv(4)) == STREAM_SCREEN
    finally:
        displays.stop(1)
    assert displays.port(1) is None
