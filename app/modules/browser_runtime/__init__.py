"""browser_runtime: open and close a browser per profile."""

from fastapi import FastAPI

from app.modules.browser_runtime import permissions as permissions


def register(app: FastAPI) -> None:
    """Nothing to wire yet: later tasks add the runtime, routes and delete guard."""
