"""browser_runtime: open and close a browser per profile."""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.browser_runtime import permissions as permissions

TEMPLATES = Path(__file__).resolve().parent / "templates"


def register(app: FastAPI) -> None:
    """Guard profiles against deleting an open browser and add the profile table column.

    The runtime itself starts on first use.
    """
    from app.modules.browser_runtime import routes
    from app.modules.browser_runtime.service import register_guard, register_row_extension_once

    register_guard(app)
    register_row_extension_once()
    env = app.state.templates.env
    env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    env.globals.update(browser_state=routes.run_state, browser_running_count=routes.running_count)
    app.include_router(routes.router)
