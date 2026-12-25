"""mcp: let Claude Code use the app through MCP at /mcp (SPEC-mcp.md, D33).

Declares mcp.use and serves /mcp with personal Bearer tokens (never the session cookie). Claude
works with exactly the permissions of the token's owner: tools/list shows only the tools they may
call, and each tool calls the `service.py` of the module it belongs to. People make and revoke
their tokens in a block on /account; a password reset or a lock drops them.
"""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.identity.middleware import register_bearer_path, register_public_prefix
from app.modules.identity.models import User
from app.modules.mcp import permissions  # noqa: F401 - declares mcp.use
from app.modules.mcp.permissions import MCP_USE

PATH = "/mcp"
TEMPLATES = Path(__file__).resolve().parent / "templates"


def verify_token(app: FastAPI, token: str) -> tuple[User, frozenset[str]] | None:
    from app.modules.mcp import tokens

    with app.state.sessionmaker() as db:
        return tokens.verify(db, token)


def register(app: FastAPI) -> None:
    from app.modules.identity import sessions
    from app.modules.identity.routes_account import AccountSection, register_account_section
    from app.modules.mcp import links, routes, server, tickets, tokens
    from app.modules.mcp.instructions import INSTRUCTIONS
    from app.modules.mcp.registry import TOOLS
    from app.modules.mcp.tools import browser, chat, inventory, me, media, muse  # noqa: F401

    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.include_router(links.router)
    register_public_prefix(app, links.UPLOAD_PREFIX)
    register_public_prefix(app, links.DOWNLOAD_PREFIX)
    app.state.mcp_upload_counter = tickets.UploadCounter()
    register_account_section(
        app, AccountSection("mcp/_account_tokens.html", routes.section_context, MCP_USE)
    )
    sessions.register_revoke_all_hook(tokens.revoke_all)
    register_bearer_path(app, PATH, verify_token, permission=MCP_USE)
    server.install(app, server.build_server(app, TOOLS, instructions=INSTRUCTIONS))
