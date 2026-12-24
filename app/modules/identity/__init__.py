"""identity: login, sessions, users, roles and permissions."""

from fastapi import FastAPI


def register(app: FastAPI) -> None:
    """Attach identity to the app (middleware, routes, menu); filled in by later tasks."""
