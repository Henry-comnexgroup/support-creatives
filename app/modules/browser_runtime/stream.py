"""The WebSocket of SC_BROWSER_DISPLAY=stream (SPEC-amend-d37): bytes between noVNC in the person's
browser and the profile's x11vnc on 127.0.0.1.

AuthMiddleware lets WebSocket scopes through untouched, so the route checks the login, the
permission and the Origin itself, before it accepts. Nothing of what goes through is logged.
"""

import asyncio
import contextlib
import logging
from urllib.parse import urlsplit

from fastapi import WebSocket
from starlette.websockets import WebSocketState

logger = logging.getLogger(__name__)

NOT_LOGGED_IN = 4401
FORBIDDEN = 4403
NOT_STREAMING = 4404
CHUNK = 65536


def same_origin(websocket: WebSocket) -> bool:
    """The page opening the socket is the app's own (a cross-site page cannot ride the cookie)."""
    origin = websocket.headers.get("origin") or ""
    host = (websocket.headers.get("host") or "").lower()
    return bool(origin) and bool(host) and urlsplit(origin).netloc.lower() == host


def subprotocol(websocket: WebSocket) -> str | None:
    """noVNC may ask for "binary"; answer it when asked."""
    return "binary" if "binary" in websocket.scope.get("subprotocols", []) else None


async def pump(websocket: WebSocket, port: int) -> None:
    """Copy both ways until either side ends, then end the other."""
    reader, writer = await asyncio.open_connection("127.0.0.1", port)

    async def to_vnc() -> None:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            data = message.get("bytes") or (message.get("text") or "").encode()
            if data:
                writer.write(data)
                await writer.drain()

    async def to_page() -> None:
        while data := await reader.read(CHUNK):
            await websocket.send_bytes(data)

    tasks = [asyncio.create_task(to_vnc()), asyncio.create_task(to_page())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        writer.close()
        with contextlib.suppress(Exception):
            await writer.wait_closed()
        if websocket.application_state is WebSocketState.CONNECTED:
            with contextlib.suppress(Exception):
                await websocket.close()
