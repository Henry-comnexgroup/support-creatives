"""gmail-accounts: the pool of Gmail accounts profiles are given (storage only, D7)."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.gmail_accounts import permissions
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.gmail_accounts import routes

    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem("Gmail", "/gmail", "mail", order=30, permission=permissions.GMAIL_VIEW)
    )
