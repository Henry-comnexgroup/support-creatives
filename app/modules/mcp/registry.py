"""The MCP tools of the app: each one names the permission it needs.

    @mcp_tool(CHAT_USE)
    def list_conversations(env: ToolEnv, page: int = 1) -> dict[str, Any]:
        \"\"\"The description Claude reads.\"\"\"

`env` carries the caller, their permissions and an open database session; it never reaches the
tool's schema. A tool says why it cannot do something by raising McpToolError.
"""

import inspect
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI
from mcp.server.mcpserver import Context
from sqlalchemy.orm import Session, sessionmaker

from app.modules.identity.models import User

NO_PERMISSION = "Bạn không có quyền dùng tool này."


class McpToolError(Exception):
    """The tool cannot do it; `message` (Vietnamese) goes back to Claude as the tool's error."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True, slots=True)
class ToolEnv:
    app: FastAPI
    user: User
    permissions: frozenset[str]
    base_url: str  # how the caller reached the app, e.g. http://localhost:8000
    db: Session | None  # open for sync tools; async tools open their own via `sessions`

    @property
    def sessions(self) -> sessionmaker[Session]:
        return self.app.state.sessionmaker

    def can(self, permission: str) -> bool:
        return permission in self.permissions

    def require(self, permission: str) -> None:
        if permission not in self.permissions:
            raise McpToolError(NO_PERMISSION)

    @property
    def session(self) -> Session:
        """The open session of a sync tool."""
        if self.db is None:
            raise RuntimeError("async tools open their own session")
        return self.db


@dataclass(frozen=True, slots=True)
class ToolSpec:
    fn: Callable[..., Any]
    permission: str
    read_only: bool = False
    open_world: bool = False
    name: str | None = None
    title: str | None = field(default=None)

    @property
    def tool_name(self) -> str:
        return self.name or self.fn.__name__

    @property
    def is_async(self) -> bool:
        return inspect.iscoroutinefunction(self.fn)

    def public_signature(self) -> inspect.Signature:
        """The tool's own signature without `env`, plus the `ctx: Context` the SDK fills in."""
        signature = inspect.signature(self.fn)
        params = [p for name, p in signature.parameters.items() if name != "env"]
        params.append(inspect.Parameter("ctx", inspect.Parameter.KEYWORD_ONLY, annotation=Context))
        return signature.replace(parameters=params)

    def public_annotations(self) -> dict[str, Any]:
        annotations = {k: v for k, v in inspect.get_annotations(self.fn).items() if k != "env"}
        annotations["ctx"] = Context
        return annotations


TOOLS: list[ToolSpec] = []


def mcp_tool(
    permission: str,
    *,
    read_only: bool = False,
    open_world: bool = False,
    name: str | None = None,
    title: str | None = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def declare(fn: Callable[..., Any]) -> Callable[..., Any]:
        TOOLS.append(ToolSpec(fn, permission, read_only, open_world, name, title))
        return fn

    return declare


def visible_names(specs: Iterable[ToolSpec], permissions: frozenset[str]) -> set[str]:
    return {spec.tool_name for spec in specs if spec.permission in permissions}
