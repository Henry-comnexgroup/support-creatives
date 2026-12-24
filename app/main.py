"""Application factory. Run with: uvicorn --factory app.main:create_app"""

from fastapi import FastAPI

from app import __version__
from app.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    # Internal tool: no public API docs.
    app = FastAPI(
        title="Support Creatives",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.settings = settings
    return app
