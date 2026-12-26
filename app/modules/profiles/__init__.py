"""profiles: browser profiles, each with a fixed fingerprint, one proxy and Gmail accounts."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.profiles import permissions, service
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.profiles import gmail_extension, gmail_routes, routes

    service.register_usage_counters()
    gmail_extension.register_once()  # the Profile column and buttons on /gmail (D34)
    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(gmail_routes.router)
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem(
            "Profile", "/profiles", "app-window", order=10, permission=permissions.PROFILES_VIEW
        )
    )
