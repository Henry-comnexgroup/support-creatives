"""browser_runtime: open and close a browser per profile."""

import logging
import os
from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.browser_runtime import permissions as permissions

TEMPLATES = Path(__file__).resolve().parent / "templates"

logger = logging.getLogger(__name__)


def register(app: FastAPI) -> None:
    """Guard profiles against deleting an open browser and add the profile table column.

    The runtime itself starts on first use.
    """
    from app.modules.browser_runtime import routes, service
    from app.modules.browser_runtime.options import display_problem
    from app.modules.browser_runtime.service import register_guard, register_row_extension_once

    register_guard(app)
    register_row_extension_once()
    env = app.state.templates.env
    env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    env.globals.update(
        browser_state=routes.run_state,
        browser_running_count=routes.running_count,
        browser_close_note=service.close_note,
    )
    app.include_router(routes.router)
    if app.state.settings.display_mode == "window" and display_problem(os.environ) is not None:
        logger.warning(
            "SC_BROWSER_HEADED=1 but there is no display (DISPLAY=%r or its X socket is missing): "
            "every open will fail until WSLg is set up or SC_BROWSER_HEADED=0",
            os.environ.get("DISPLAY", ""),
        )
