"""Call the app's /mcp with the official MCP client, in-process (httpx2 ASGI transport, no port).

    with McpTestClient(app, token) as mcp:
        result = mcp.call("whoami")

The app's lifespan (which runs the MCP session manager) is entered once for the block, so do not
open a `with TestClient(app)` on the same app inside it.
"""

import json
from collections.abc import Awaitable, Callable
from contextlib import AbstractContextManager
from types import TracebackType
from typing import Any, TypeVar

import httpx2
from anyio.from_thread import BlockingPortal, start_blocking_portal
from fastapi import FastAPI
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.types import CallToolResult

T = TypeVar("T")
BASE_URL = "http://testserver"


class McpTestClient:
    def __init__(self, app: FastAPI, token: str, base_url: str = BASE_URL) -> None:
        self.app, self.token, self.base_url = app, token, base_url
        self._portal_cm: AbstractContextManager[BlockingPortal] | None = None
        self._lifespan: AbstractContextManager[Any] | None = None
        self.portal: BlockingPortal

    def __enter__(self) -> "McpTestClient":
        self._portal_cm = start_blocking_portal()
        self.portal = self._portal_cm.__enter__()
        self._lifespan = self.portal.wrap_async_context_manager(
            self.app.router.lifespan_context(self.app)
        )
        self._lifespan.__enter__()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        assert self._lifespan is not None and self._portal_cm is not None
        try:
            self._lifespan.__exit__(exc_type, exc, traceback)
        finally:
            self._portal_cm.__exit__(exc_type, exc, traceback)

    def _run(self, action: Callable[[Client], Awaitable[T]], token: str | None) -> T:
        async def run() -> T:
            headers = {"Authorization": f"Bearer {token or self.token}"}
            transport = httpx2.ASGITransport(app=self.app)
            async with httpx2.AsyncClient(
                transport=transport, base_url=self.base_url, headers=headers, timeout=30
            ) as http:
                url = f"{self.base_url}/mcp"
                async with Client(streamable_http_client(url, http_client=http)) as client:
                    return await action(client)

        return self.portal.call(run)

    def call(
        self, tool: str, arguments: dict[str, Any] | None = None, *, token: str | None = None
    ) -> CallToolResult:
        return self._run(lambda client: client.call_tool(tool, arguments or {}), token)

    def data(self, tool: str, arguments: dict[str, Any] | None = None) -> Any:
        """The structured result of a call that must succeed."""
        result = self.call(tool, arguments)
        assert not result.is_error, error_text(result)
        if result.structured_content is not None:
            content = result.structured_content
            return content.get("result", content) if set(content) == {"result"} else content
        return json.loads(result.content[0].text)  # type: ignore[union-attr]

    def tools(self, *, token: str | None = None) -> list[str]:
        async def names(client: Client) -> list[str]:
            return sorted(tool.name for tool in (await client.list_tools()).tools)

        return self._run(names, token)

    def instructions(self) -> str | None:
        async def read(client: Client) -> str | None:
            return client.instructions

        return self._run(read, None)


def error_text(result: CallToolResult) -> str:
    return " ".join(getattr(block, "text", "") for block in result.content)
