"""chat: each user's conversations with text, images and videos (sending out comes later)."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.chat import permissions
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.chat import routes

    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem("Chat", "/chat", "message-circle", order=40, permission=permissions.CHAT_USE)
    )
