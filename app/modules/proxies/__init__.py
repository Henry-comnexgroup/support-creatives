"""proxies: the proxy pool that profiles open their browser through."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.proxies import permissions
from app.nav import NavItem

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    from app.modules.proxies import routes
    from app.modules.proxies.geoip import find_database, open_geoip

    app.state.geoip = open_geoip(find_database(app.state.settings.geoip_db))
    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    app.state.nav.register(
        NavItem("Proxy", "/proxies", "globe", order=20, permission=permissions.PROXIES_VIEW)
    )
