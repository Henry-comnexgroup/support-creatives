"""identity: login, sessions, users, roles and permissions."""

from fastapi import FastAPI


def register(app: FastAPI) -> None:
    from app.modules.identity.service_roles import sync_permissions

    with app.state.sessionmaker() as db:
        sync_permissions(db)
