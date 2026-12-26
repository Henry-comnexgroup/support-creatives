"""Application factory. Run with: uvicorn --factory app.main:create_app"""

import logging
import mimetypes
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import __version__, health
from app.config import Env, Settings, get_settings
from app.crypto import Cipher
from app.db import make_engine, make_sessionmaker
from app.modules import register_all
from app.nav import NavRegistry
from app.web import STATIC_DIR, errors, routes, ui_kit
from app.web.render import create_templates

# Windows may map .js to text/plain in its registry; pin the types we serve.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("image/svg+xml", ".svg")


def configure_logging(level: str) -> None:
    """SC_LOG_LEVEL for the app's own loggers; uvicorn keeps configuring its own."""
    if not logging.getLogger().handlers:
        logging.basicConfig(format="%(levelname)-5s [%(name)s] %(message)s")
    logging.getLogger("app").setLevel(level.upper())


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    for hook in list(app.state.startup_hooks):
        try:
            hook()
        except Exception:
            logging.getLogger(__name__).exception("Startup hook failed")
    async with AsyncExitStack() as stack:
        for context in list(app.state.lifespan_contexts):
            try:
                await stack.enter_async_context(context())
            except Exception:
                logging.getLogger(__name__).exception("Lifespan context failed to start")
        yield
    for hook in list(app.state.shutdown_hooks):
        try:
            hook()
        except Exception:
            logging.getLogger(__name__).exception("Shutdown hook failed")
    app.state.engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    # Internal tool: no public API docs.
    app = FastAPI(
        title="Support Creatives",
        version=__version__,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=_lifespan,
    )
    app.state.settings = settings
    app.state.cipher = Cipher(settings.encryption_key)
    app.state.engine = make_engine(settings.database_url)
    app.state.sessionmaker = make_sessionmaker(app.state.engine)
    app.state.templates = create_templates()
    app.state.nav = NavRegistry()
    app.state.context_processors = []
    # Modules append callables run at startup (background workers) and at shutdown, in order, before
    # the engine is disposed.
    startup_hooks: list[Callable[[], None]] = []
    app.state.startup_hooks = startup_hooks
    shutdown_hooks: list[Callable[[], None]] = []
    app.state.shutdown_hooks = shutdown_hooks
    # Async context managers that wrap the running app (entered in order, exited in reverse),
    # e.g. the MCP session manager.
    lifespan_contexts: list[Callable[[], AbstractAsyncContextManager[None]]] = []
    app.state.lifespan_contexts = lifespan_contexts
    register_all(app)
    app.include_router(health.router)
    app.include_router(routes.router)
    if settings.env is not Env.PROD:
        app.include_router(ui_kit.router)
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    errors.install(app)
    return app
