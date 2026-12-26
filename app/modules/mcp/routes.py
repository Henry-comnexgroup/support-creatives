"""Routes of mcp outside /mcp itself: the token block on /account."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity import clock
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.identity.routes_account import render_account
from app.modules.mcp import tokens
from app.modules.mcp.permissions import MCP_USE
from app.web.toast import redirect_with_toast

router = APIRouter(include_in_schema=False)
CanUseMcp = Annotated[User, Depends(require(MCP_USE))]

SERVER_NAME = "support-creatives"


def connect_command(base_url: str, token: str) -> str:
    """The line the user pastes into a terminal so Claude Code knows the app."""
    return (
        f"claude mcp add --transport http {SERVER_NAME} {base_url}/mcp "
        f'--header "Authorization: Bearer {token}"'
    )


def section_context(request: Request, db: Session, me: User) -> dict[str, Any]:
    """What `_account_tokens.html` reads; a POST below adds the new token or a label error."""
    return {
        "tokens": tokens.list_for(db, me.id),
        "now": clock.now(),
        "new_token": None,
        "command": None,
        "label_value": "",
        "label_error": None,
    } | getattr(request.state, "mcp_section", {})


@router.post("/account/mcp-tokens")
def create_token(
    request: Request, db: DbSession, user: CanUseMcp, label: Annotated[str, Form()] = ""
) -> Response:
    days = request.app.state.settings.mcp_token_days
    try:
        created = tokens.create(db, user.id, label, days=days)
    except tokens.TokenError as error:
        request.state.mcp_section = {"label_value": label, "label_error": error.message}
        return render_account(request, db, user, status_code=422)
    base_url = str(request.base_url).rstrip("/")
    request.state.mcp_section = {
        "new_token": created.token,
        "command": connect_command(base_url, created.token),
    }
    return render_account(request, db, user)


@router.post("/account/mcp-tokens/{token_id}/delete")
def delete_token(request: Request, db: DbSession, user: CanUseMcp, token_id: int) -> Response:
    if not tokens.revoke(db, user.id, token_id):
        raise HTTPException(status_code=404, detail="Không tìm thấy token")
    return redirect_with_toast(request, "/account", "Đã thu hồi token.")
