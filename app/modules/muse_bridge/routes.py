"""/muse: the Gmail picker in the chat header (SPEC-muse-bridge.md, assumption 2)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.chat import service as chat_service
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.muse_bridge import service
from app.modules.muse_bridge.models import RATIOS, MuseKind
from app.modules.muse_bridge.permissions import MUSE_USE
from app.modules.muse_login import service as muse_login
from app.web.render import render

router = APIRouter(prefix="/muse", include_in_schema=False)
CanMuse = Annotated[User, Depends(require(MUSE_USE))]


def _picker(
    request: Request,
    db: Session,
    user: User,
    conversation_id: int,
    *,
    error: str = "",
    status: int = 200,
) -> Response:
    try:
        conversation = chat_service.owned_conversation(db, user.id, conversation_id)
    except chat_service.ChatNotFoundError:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại") from None
    app = request.app
    row = service.settings_of(db, conversation.id)
    selected = row.gmail_account_id if row is not None else None
    # D39 (L10): ask whether the login runs BEFORE reading the Gmail's state. Asked after, a login
    # that saves its cookies in between shows the old state ("chưa có cookie") and stops polling.
    running = selected is not None and muse_login.login_running(selected)
    current, warning = service.picked(db, app.state.cipher, row, True if running else None)
    on = service.configured(app)
    seen = frozenset({selected}) if running else frozenset()
    choices, unusable = service.options(db, app.state.cipher, seen) if on else ([], [])
    return render(
        request,
        "muse_bridge/_picker.html",
        status_code=status,
        conversation=conversation,
        configured=on,
        choices=choices,
        unusable=unusable,
        selected=selected,
        ratio=row.ratio if row is not None else "9:16",
        ratios=RATIOS,
        kind=(row.kind if row is not None else None) or MuseKind.VIDEO,
        kinds=((MuseKind.VIDEO, "Video"), (MuseKind.IMAGE, "Ảnh")),
        current=current,
        warning=error or warning,
        polling=running or (selected is not None and muse_login.login_running(selected)),
    )


@router.get("/conversations/{conversation_id}/picker", response_class=HTMLResponse)
def picker(request: Request, conversation_id: int, db: DbSession, user: CanMuse) -> Response:
    return _picker(request, db, user, conversation_id)


@router.post("/conversations/{conversation_id}", response_class=HTMLResponse)
def save(
    request: Request,
    conversation_id: int,
    db: DbSession,
    user: CanMuse,
    gmail_account_id: Annotated[str, Form()] = "",
    ratio: Annotated[str, Form()] = "9:16",
    kind: Annotated[str | None, Form()] = None,
) -> Response:
    if not service.configured(request.app):
        raise HTTPException(status_code=409, detail="Chưa cấu hình tool-muse")
    gmail_id = int(gmail_account_id) if gmail_account_id.strip().isdigit() else None
    try:
        service.save_settings(request.app, db, user.id, conversation_id, gmail_id, ratio, kind)
    except chat_service.ChatNotFoundError:
        raise HTTPException(status_code=404, detail="Không tìm thấy hội thoại") from None
    except service.SettingsError as error:
        return _picker(request, db, user, conversation_id, error=str(error), status=422)
    return _picker(request, db, user, conversation_id)
