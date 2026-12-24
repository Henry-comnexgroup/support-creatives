"""identity: login, sessions, users, roles and permissions."""

from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from jinja2 import FileSystemLoader

from app.config import Env
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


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
    from app.modules.identity import routes_account, routes_auth, routes_roles, routes_users
    from app.modules.identity.bootstrap import ensure_first_admin
    from app.modules.identity.middleware import AuthMiddleware
    from app.modules.identity.passwords import Passwords
    from app.modules.identity.permissions import ROLES_MANAGE, USERS_VIEW
    from app.modules.identity.service_roles import sync_permissions

    app.state.passwords = Passwords(fast=app.state.settings.env is Env.TEST)
    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    with app.state.sessionmaker() as db:
        sync_permissions(db)
        ensure_first_admin(db, app.state.settings, app.state.passwords)
    app.state.context_processors.append(template_context)
    app.include_router(routes_auth.router)
    app.include_router(routes_account.router)
    app.include_router(routes_users.router)
    app.include_router(routes_roles.router)
    app.state.nav.register(
        NavItem("Tài khoản", "/users", "users", section="admin", order=10, permission=USERS_VIEW)
    )
    app.state.nav.register(
        NavItem(
            "Nhóm quyền",
            "/roles",
            "shield-check",
            section="admin",
            order=20,
            permission=ROLES_MANAGE,
        )
    )
    app.add_middleware(AuthMiddleware)
