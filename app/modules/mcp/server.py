"""The MCP server behind /mcp: the SDK's MCPServer, stateless, JSON responses, one per app.

The SDK's Streamable HTTP route is copied into the app's router (not mounted), so /mcp answers
without a redirect and unknown paths keep the app's own 404. AuthMiddleware has already checked
the Bearer token and put the user and their permissions on `request.state`.
"""

import logging
import time
from collections.abc import Callable, Iterable
from contextlib import AbstractAsyncContextManager
from typing import Any

from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from starlette.requests import Request
from starlette.routing import BaseRoute

from app import __version__
from app.modules.mcp.registry import NO_PERMISSION, McpToolError, ToolEnv, ToolSpec, visible_names

logger = logging.getLogger("app.modules.mcp")

NAME = "support-creatives"
PATH = "/mcp"
SERVER_ERROR = "Lỗi máy chủ, xem log của app."
# Only browsers send Origin, and nothing in a browser should drive /mcp; Host is not checked so the
# app answers on localhost and on its LAN address alike.
SECURITY = TransportSecuritySettings(validate_host=False, allowed_origins=[])


def _request(ctx: Context) -> Request:
    request = ctx.request_context.request
    if not isinstance(request, Request):
        raise RuntimeError("tools run only behind /mcp")
    return request


def _env(app: FastAPI, request: Request, db: Any) -> ToolEnv:
    return ToolEnv(
        app=app,
        user=request.state.user,
        permissions=request.state.permissions,
        base_url=str(request.base_url).rstrip("/"),
        db=db,
    )


class _CallLog:
    """One log line per call: tool, user, time, outcome. Never the arguments."""

    def __init__(self, spec: ToolSpec, user_id: int) -> None:
        self.spec, self.user_id, self.start = spec, user_id, time.monotonic()

    def done(self, outcome: str) -> None:
        ms = round((time.monotonic() - self.start) * 1000)
        logger.info("mcp tool=%s user=%s ms=%s %s", self.spec.tool_name, self.user_id, ms, outcome)


def _check(spec: ToolSpec, request: Request) -> None:
    if spec.permission not in request.state.permissions:
        raise ToolError(NO_PERMISSION)


def _failed(spec: ToolSpec, log: _CallLog, error: Exception) -> ToolError:
    if isinstance(error, McpToolError):
        log.done("error")
        return ToolError(error.message)
    logger.exception("mcp tool=%s raised", spec.tool_name)
    log.done("error")
    return ToolError(SERVER_ERROR)


def _wrap(app: FastAPI, spec: ToolSpec) -> Callable[..., Any]:
    """The function the SDK registers: checks permission, opens the session, maps errors."""
    if spec.is_async:

        async def wrapper(ctx: Context, **kwargs: Any) -> Any:
            request = _request(ctx)
            _check(spec, request)
            log = _CallLog(spec, request.state.user.id)
            try:
                result = await spec.fn(_env(app, request, None), **kwargs)
            except ToolError:
                log.done("error")
                raise
            except Exception as error:
                raise _failed(spec, log, error) from None
            log.done("ok")
            return result

    else:

        def wrapper(ctx: Context, **kwargs: Any) -> Any:  # the SDK runs it in a worker thread
            request = _request(ctx)
            _check(spec, request)
            log = _CallLog(spec, request.state.user.id)
            try:
                with app.state.sessionmaker() as db:
                    result = spec.fn(_env(app, request, db), **kwargs)
            except ToolError:
                log.done("error")
                raise
            except Exception as error:
                raise _failed(spec, log, error) from None
            log.done("ok")
            return result

    wrapper.__name__ = spec.tool_name
    wrapper.__qualname__ = spec.tool_name
    wrapper.__doc__ = spec.fn.__doc__
    wrapper.__signature__ = spec.public_signature()  # type: ignore[attr-defined]
    wrapper.__annotations__ = spec.public_annotations()
    return wrapper


def _hide_tools(specs: list[ToolSpec]) -> Callable[..., Any]:
    """Server middleware: tools/list shows only the tools the caller holds the permission for."""

    async def hide(ctx: Any, call_next: Callable[[Any], Any]) -> Any:
        result = await call_next(ctx)
        if ctx.method == "tools/list" and isinstance(result, dict) and ctx.request is not None:
            allowed = visible_names(specs, ctx.request.state.permissions)
            result["tools"] = [t for t in result.get("tools", []) if t.get("name") in allowed]
        return result

    return hide


def build_server(
    app: FastAPI, specs: Iterable[ToolSpec], instructions: str | None = None
) -> MCPServer:
    tools = list(specs)
    server = MCPServer(
        NAME,
        title="Support Creatives",
        version=__version__,
        instructions=instructions,
        log_level=None,
        middleware=[_hide_tools(tools)],
    )
    for spec in tools:
        server.add_tool(
            _wrap(app, spec),
            name=spec.tool_name,
            title=spec.title,
            annotations=ToolAnnotations(
                read_only_hint=spec.read_only,
                destructive_hint=None if spec.read_only else False,
                open_world_hint=spec.open_world,
            ),
        )
    return server


def install(app: FastAPI, server: MCPServer) -> None:
    """Serve `server` at /mcp, replacing a server installed before (tests swap in their own)."""
    http_app = server.streamable_http_app(
        streamable_http_path=PATH,
        stateless_http=True,
        json_response=True,
        transport_security=SECURITY,
    )
    if getattr(app.state, "mcp_server", None) is None:
        app.state.lifespan_contexts.append(lambda: _run(app))
    app.state.mcp_server = server
    routes: list[BaseRoute] = app.router.routes
    routes[:] = [route for route in routes if getattr(route, "path", None) != PATH]
    routes.extend(route for route in http_app.routes if getattr(route, "path", None) == PATH)


def _run(app: FastAPI) -> AbstractAsyncContextManager[None]:
    """The session manager of the server installed when the app starts."""
    return app.state.mcp_server.session_manager.run()
