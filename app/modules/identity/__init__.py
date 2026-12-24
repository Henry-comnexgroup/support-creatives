"""identity: login, sessions, users, roles and permissions."""

from fastapi import FastAPI

from app.config import Env


def register(app: FastAPI) -> None:
    from app.modules.identity.middleware import AuthMiddleware
    from app.modules.identity.passwords import Passwords
    from app.modules.identity.service_roles import sync_permissions

    app.state.passwords = Passwords(fast=app.state.settings.env is Env.TEST)
    with app.state.sessionmaker() as db:
        sync_permissions(db)
    app.add_middleware(AuthMiddleware)
