"""browser_runtime: open and close a browser per profile."""

from fastapi import FastAPI

from app.modules.browser_runtime import permissions as permissions


def register(app: FastAPI) -> None:
    """Guard profiles against deleting an open browser. The runtime itself starts on first use."""
    from app.modules.browser_runtime.service import register_guard

    register_guard(app)
