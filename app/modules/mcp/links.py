"""/mcp/upload/{ticket} and /mcp/download/{ticket}: Claude Code moves files with `curl`.

Both are public paths for AuthMiddleware: the signed ticket is the credential (bound to one user
and checked against that user's permissions now), so the MCP token never sits in a shell command.
"""

from contextlib import suppress

from fastapi import APIRouter, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity import clock
from app.modules.identity.models import User
from app.modules.identity.service_roles import effective_permissions
from app.modules.mcp import tickets
from app.modules.media import service as media_service
from app.modules.media.permissions import MEDIA_MANAGE, MEDIA_UPLOAD, MEDIA_VIEW

router = APIRouter(include_in_schema=False)


UPLOAD_PREFIX = "/mcp/upload/"
DOWNLOAD_PREFIX = "/mcp/download/"
NO_UPLOAD = "Bạn không còn quyền tải tệp lên kho."
NO_VIEW = "Bạn không còn quyền xem kho media."
FULL = f"Link này đã nhận đủ {tickets.UPLOAD_MAX_FILES} tệp. Hãy xin link mới."


def _refuse(status: int, message: str) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=status)


def _ticket_user(
    db: Session, request: Request, raw: str, kind: str, needs: str
) -> tuple[tickets.Ticket, User, frozenset[str]] | JSONResponse:
    try:
        ticket = tickets.read(request.app.state.settings.secret_key, raw, kind, now=clock.now())
    except tickets.TicketError as error:
        return _refuse(403, error.message)
    user = db.get(User, ticket.user_id)
    active = user is not None and user.is_active
    permissions = effective_permissions(user) if active else frozenset()
    if user is None or needs not in permissions:
        return _refuse(403, NO_UPLOAD if kind == "up" else NO_VIEW)
    return ticket, user, permissions


@router.post(UPLOAD_PREFIX + "{ticket}")
def upload(
    request: Request, db: DbSession, ticket: str, file: UploadFile, type_id: int | None = None
) -> JSONResponse:
    checked = _ticket_user(db, request, ticket, "up", MEDIA_UPLOAD)
    if isinstance(checked, JSONResponse):
        return checked
    found, user, permissions = checked
    if not request.app.state.mcp_upload_counter.take(found, now=clock.now()):
        return _refuse(403, FULL)
    try:
        result = media_service.store_file(
            db, request.app.state.settings, file.file, file.filename, "upload", user.id
        )
    except media_service.NotMediaError as error:
        return _refuse(415, str(error))
    except media_service.DiskFullError as error:
        return _refuse(507, str(error))
    item = result.item
    if type_id is not None and MEDIA_MANAGE in permissions and item.type_id is None:
        # the file is stored either way; an unknown type is just not given
        with suppress(media_service.MediaTypeNotFoundError):
            media_service.set_item_type(db, item, type_id)
    return JSONResponse(
        {"media_id": item.id, "name": item.name, "kind": item.kind, "duplicate": result.existed}
    )


@router.get(DOWNLOAD_PREFIX + "{ticket}", response_model=None)
def download(request: Request, db: DbSession, ticket: str) -> FileResponse | JSONResponse:
    checked = _ticket_user(db, request, ticket, "down", MEDIA_VIEW)
    if isinstance(checked, JSONResponse):
        return checked
    found, _, _ = checked
    item = media_service.get_item(db, found.media_id or 0)
    path = media_service.original_file(request.app.state.settings, item) if item else None
    if item is None or path is None:
        return _refuse(404, "Không tìm thấy tệp trong kho.")
    return FileResponse(path, media_type=item.mime, filename=item.name)
