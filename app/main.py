"""Application factory. Run with: uvicorn --factory app.main:create_app"""

from fastapi import FastAPI

from app import __version__


def create_app() -> FastAPI:
    # Internal tool: no public API docs.
    return FastAPI(
        title="Support Creatives",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
