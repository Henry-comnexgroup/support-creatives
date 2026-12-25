"""muse-bridge: send chat messages to tool-muse to make videos, and bring the videos back (D32).

SPEC-muse-bridge.md. Declares muse.use, mounts the Gmail picker and puts it in the chat header.
"""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader

from app.modules.chat import service as chat_service
from app.modules.muse_bridge import permissions  # noqa: F401 - declares muse.use

TEMPLATES = Path(__file__).resolve().parent / "templates"
TOOL = "muse_bridge/_tool.html"


def register(app: FastAPI) -> None:
    from app.modules.muse_bridge import routes

    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    chat_service.register_conversation_tool(TOOL)  # once per process: the registry ignores repeats
