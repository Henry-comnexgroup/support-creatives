"""media: the shared store of images and videos (kho media), kept as uploaded."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.media import permissions, storage
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.media import routes

    storage.cleanup_tmp(app.state.settings.data_dir)  # uploads cut short by a restart
    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem("Kho media", "/media", "image", order=50, permission=permissions.MEDIA_VIEW)
    )
