"""muse-bridge: send chat messages to tool-muse to make videos, and bring the videos back (D32).

SPEC-muse-bridge.md. Declares muse.use, mounts the Gmail picker, puts it in the chat header, and
hands outgoing messages (and "Gửi lại") of conversations with a Gmail to the bridge's worker.
"""

from pathlib import Path

from fastapi import FastAPI
from jinja2 import FileSystemLoader
from sqlalchemy.orm import Session

from app.modules.chat import service as chat_service
from app.modules.muse_bridge import permissions  # noqa: F401 - declares muse.use

TEMPLATES = Path(__file__).resolve().parent / "templates"
TOOL = "muse_bridge/_tool.html"


def register(app: FastAPI) -> None:
    from app.modules.muse_bridge import routes, service
    from app.modules.muse_bridge.worker import worker_of

    app.state.templates.env.loader.loaders.append(FileSystemLoader(TEMPLATES))
    app.include_router(routes.router)
    chat_service.register_conversation_tool(TOOL)  # once per process: the registry ignores repeats

    worker = worker_of(app)

    def applies(db: Session, conversation_id: int) -> bool:
        return service.configured(app) and service.applies(db, conversation_id)

    def hand_over(message: chat_service.OutgoingMessage) -> None:
        worker.enqueue(message.id)

    app.state.startup_hooks.append(worker.start)
    app.state.shutdown_hooks.append(worker.stop)
    app.state.shutdown_hooks.append(chat_service.register_outgoing_handler(hand_over, applies))
    app.state.shutdown_hooks.append(chat_service.register_retry_handler(hand_over, applies))
