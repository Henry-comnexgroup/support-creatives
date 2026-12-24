"""Feature modules, registered by create_app() in this order.

identity comes first: it adds the auth middleware.
"""

from types import ModuleType

from fastapi import FastAPI

from app.modules import identity

MODULES: tuple[ModuleType, ...] = (identity,)


def register_all(app: FastAPI) -> None:
    for module in MODULES:
        module.register(app)
