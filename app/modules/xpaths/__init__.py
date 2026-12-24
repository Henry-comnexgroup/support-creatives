"""xpaths: the XPaths the browser automation uses, edited by admins without touching code."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.xpaths import permissions
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.xpaths import routes

    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem(
            "XPath",
            "/xpaths",
            "code-xml",
            section="admin",
            order=30,
            permission=permissions.XPATHS_VIEW,
        )
    )
