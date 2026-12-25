"""/media: the store page, uploads, thumbnails, originals and downloads.

Uploads are the raw request body (no multipart), streamed to disk; the file name and the source
come in headers. Errors are JSON `{"error": "<Vietnamese message>"}` for the page's script.
"""

from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.media import naming, service
from app.modules.media.models import MediaItem
from app.modules.media.permissions import MEDIA_MANAGE, MEDIA_UPLOAD, MEDIA_VIEW
from app.pagination import parse_page
from app.web.render import render

router = APIRouter(prefix="/media", include_in_schema=False)
CanView = Annotated[User, Depends(require(MEDIA_VIEW))]
CanUpload = Annotated[User, Depends(require(MEDIA_UPLOAD))]
CanManage = Annotated[User, Depends(require(MEDIA_MANAGE))]
FormStr = Annotated[str, Form()]

UPLOAD_SOURCES = ("upload", "paste")
GRID_TARGET = "media-grid"
KIND_OPTIONS = (("", "Tất cả"), ("image", "Ảnh"), ("video", "Video"))
THUMB_MIME = {"webp": "image/webp", "jpeg": "image/jpeg"}
# An original is shown as-is: never let the browser guess its type or run anything in it.
ORIGINAL_HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox"}
THUMB_CACHE = {
    "Cache-Control": "private, max-age=31536000, immutable"
}  # an id's thumb never changes


def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status)


def _item_or_404(db: Session, media_id: int) -> MediaItem:
    item = service.get_item(db, media_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp")
    return item


def _int_header(request: Request, name: str) -> int | None:
    raw = request.headers.get(name, "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        raise service.ThumbError(f"Giá trị {name} không hợp lệ.") from None


async def _read_limited(request: Request, limit: int) -> bytes | None:
    """The whole body, or None as soon as it grows past `limit` bytes."""
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            return None
    return bytes(data)


@router.post("/uploads")
async def upload(request: Request, user: CanUpload, db: DbSession) -> JSONResponse:
    source = request.headers.get("x-media-source", "upload")
    if source not in UPLOAD_SOURCES:
        return _error(422, "Nguồn tệp không hợp lệ.")
    name = unquote(request.headers.get("x-filename", ""))
    settings = request.app.state.settings
    try:
        result = await service.store_upload(db, settings, request.stream(), name, source, user.id)
    except service.NotMediaError as exc:
        return _error(415, str(exc))
    except service.DiskFullError as exc:
        return _error(507, str(exc))
    entry = service.viewer_entry(result.item) | {"existed": result.existed}
    return JSONResponse(entry, status_code=200 if result.existed else 201)


@router.put("/{media_id}/thumb")
async def put_thumb(
    media_id: int, request: Request, user: CanUpload, db: DbSession
) -> JSONResponse:
    item = await run_in_threadpool(_item_or_404, db, media_id)
    content = await _read_limited(request, service.MAX_THUMB_BYTES)
    if content is None:
        return _error(422, "Ảnh đại diện lớn hơn 1 MB.")
    try:
        sizes = [_int_header(request, h) for h in ("x-width", "x-height", "x-duration-ms")]
        item = await run_in_threadpool(
            service.store_thumb, db, request.app.state.settings, item, content, *sizes
        )
    except service.ThumbError as exc:
        return _error(422, str(exc))
    except service.ThumbConflictError as exc:
        return _error(409, str(exc))
    return JSONResponse(service.viewer_entry(item))


@router.post("/{media_id}/thumb-unsupported")
def thumb_unsupported(media_id: int, user: CanUpload, db: DbSession) -> JSONResponse:
    item = _item_or_404(db, media_id)
    try:
        item = service.mark_thumb_unsupported(db, item)
    except service.ThumbConflictError as exc:
        return _error(409, str(exc))
    return JSONResponse(service.viewer_entry(item))


@router.get("/{media_id}/thumb")
def thumb(media_id: int, request: Request, user: CanView, db: DbSession) -> FileResponse:
    item = _item_or_404(db, media_id)
    path = service.thumb_file(request.app.state.settings, item)
    if path is None or item.thumb_format is None:
        raise HTTPException(status_code=404, detail="Tệp chưa có ảnh đại diện")
    return FileResponse(path, media_type=THUMB_MIME[item.thumb_format], headers=THUMB_CACHE)


@router.get("/{media_id}/file")
def original(media_id: int, request: Request, user: CanView, db: DbSession) -> FileResponse:
    item = _item_or_404(db, media_id)
    path = service.original_file(request.app.state.settings, item)
    if path is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp")
    return FileResponse(
        path,
        media_type=item.mime,
        headers=ORIGINAL_HEADERS,
        filename=item.name,
        content_disposition_type="inline",
    )


@router.get("/{media_id}/download")
def download(media_id: int, request: Request, user: CanView, db: DbSession) -> FileResponse:
    item = _item_or_404(db, media_id)
    path = service.original_file(request.app.state.settings, item)
    if path is None:
        raise HTTPException(status_code=404, detail="Không tìm thấy tệp")
    return FileResponse(path, media_type=item.mime, headers=ORIGINAL_HEADERS, filename=item.name)


@router.post("/{media_id}/name")
def rename(media_id: int, db: DbSession, _user: CanManage, name: FormStr = "") -> JSONResponse:
    """Rename a file (D31): `name` is the part before the extension, which stays."""
    item = _item_or_404(db, media_id)
    try:
        item = service.rename_item(db, item, name)
    except naming.MediaNameError as exc:
        return _error(422, str(exc))
    return JSONResponse(service.viewer_entry(item))


@router.get("", response_class=HTMLResponse)
def store_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    kind: str = "",
    q: str = "",
    page: str | None = None,
) -> HTMLResponse:
    filters = service.MediaFilter.parse(kind, q)
    result = service.list_media(db, filters, parse_page(page))
    context = {
        "page": result,
        "entries": [service.viewer_entry(item) for item in result.items],
        "filters": filters,
        "params": filters.params(),
        "kind_options": KIND_OPTIONS,
    }
    if request.headers.get("hx-target") == GRID_TARGET:
        return render(request, "media/_grid.html", **context)
    return render(request, "media/media.html", stats=service.stats(db), **context)


@router.get("/entries")
def store_entries(db: DbSession, _user: CanView, kind: str = "", q: str = "") -> JSONResponse:
    return JSONResponse(service.filtered_entries(db, service.MediaFilter.parse(kind, q)))
