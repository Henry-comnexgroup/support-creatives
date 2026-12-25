"""mcp: let Claude Code use the app through MCP at /mcp (SPEC-mcp.md, D33).

Declares mcp.use and serves /mcp with personal Bearer tokens (never the session cookie). Claude
works with exactly the permissions of the token's owner: tools/list shows only the tools they may
call, and each tool calls the `service.py` of the module it belongs to.
"""

from fastapi import FastAPI

from app.modules.identity.middleware import register_bearer_path
from app.modules.identity.models import User
from app.modules.mcp import permissions  # noqa: F401 - declares mcp.use
from app.modules.mcp.permissions import MCP_USE

PATH = "/mcp"


def verify_token(app: FastAPI, token: str) -> tuple[User, frozenset[str]] | None:
    from app.modules.mcp import tokens

    with app.state.sessionmaker() as db:
        return tokens.verify(db, token)


def register(app: FastAPI) -> None:
    from app.modules.mcp import server
    from app.modules.mcp.registry import TOOLS
    from app.modules.mcp.tools import me  # noqa: F401 - declares the tools of each group

    register_bearer_path(app, PATH, verify_token, permission=MCP_USE)
    server.install(app, server.build_server(app, TOOLS))
