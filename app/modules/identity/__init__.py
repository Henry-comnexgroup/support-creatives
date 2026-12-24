"""identity: login, sessions, users, roles and permissions."""

from typing import Any

from fastapi import FastAPI, Request

from app.config import Env
from app.nav import NavItem


def template_context(request: Request) -> dict[str, Any]:
    """Who is logged in and what they may do, for every rendered page."""
    permissions: frozenset[str] = getattr(request.state, "permissions", frozenset())
    session = getattr(request.state, "session", None)

    def can_see(item: NavItem) -> bool:
        return item.permission is None or item.permission in permissions

    return {
        "current_user": getattr(request.state, "user", None),
        "can": lambda permission: permission in permissions,
        "csrf_token": session.csrf_token if session is not None else "",
        "nav_can_see": can_see,
    }


def register(app: FastAPI) -> None:
    from app.modules.identity.middleware import AuthMiddleware
    from app.modules.identity.passwords import Passwords
    from app.modules.identity.service_roles import sync_permissions

    app.state.passwords = Passwords(fast=app.state.settings.env is Env.TEST)
    with app.state.sessionmaker() as db:
        sync_permissions(db)
    app.state.context_processors.append(template_context)
    app.add_middleware(AuthMiddleware)
