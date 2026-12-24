"""proxies: the proxy pool that profiles open their browser through."""

from fastapi import FastAPI

from app.modules.proxies import permissions  # noqa: F401 - declares proxies.* at import time


def register(app: FastAPI) -> None:
    """Attach routes and the menu item (added in later tasks)."""
