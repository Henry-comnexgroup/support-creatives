"""Feature modules, registered by create_app() in this order.

identity comes first: it adds the auth middleware.
"""

from types import ModuleType

from fastapi import FastAPI

from app.modules import (
    browser_runtime,
    gmail_accounts,
    identity,
    profiles,
    proxies,
    sniffing,
    xpaths,
)

MODULES: tuple[ModuleType, ...] = (
    identity,
    proxies,
    gmail_accounts,
    xpaths,
    profiles,
    browser_runtime,
    sniffing,
)


def register_all(app: FastAPI) -> None:
    for module in MODULES:
        module.register(app)
