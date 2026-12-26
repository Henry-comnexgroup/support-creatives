"""profiles: browser profiles, each with a fixed fingerprint, one proxy and Gmail accounts."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.profiles import permissions, service
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.profiles import routes

    service.register_usage_counters()
    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem(
            "Profile", "/profiles", "app-window", order=10, permission=permissions.PROFILES_VIEW
        )
    )
