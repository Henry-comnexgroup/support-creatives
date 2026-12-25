"""/sniff: start and stop a recording on a profile's running browser (sniffing.run)."""

from dataclasses import dataclass
from datetime import datetime
from types import SimpleNamespace
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import service as profiles
from app.modules.profiles.models import Profile
from app.modules.sniffing import service, store
from app.modules.sniffing.permissions import SNIFFING_DOWNLOAD, SNIFFING_RUN
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/sniff", include_in_schema=False)
CanRun = Annotated[User, Depends(require(SNIFFING_RUN))]
CanDownload = Annotated[User, Depends(require(SNIFFING_DOWNLOAD))]


def sniff_info(request: Request, profile_id: int) -> service.SniffInfo | None:
    """The recording of a profile. Never creates the manager just to draw a table."""
    manager = getattr(request.app.state, "sniff_manager", None)
    return manager.info(profile_id) if manager is not None else None


def recording_count(request: Request) -> int:
    manager = getattr(request.app.state, "sniff_manager", None)
    return len(manager.recording_ids()) if manager is not None else 0


def _get(db: Session, profile_id: int) -> Profile:
    profile = profiles.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(status_code=404)
    return profile


def _update(request: Request, profile_id: int) -> HTMLResponse:
    # the templates only need the id, so polling does not touch the database
    return render(request, "sniffing/_update.html", p=SimpleNamespace(id=profile_id, name=""))


def _named(request: Request, profile: Profile) -> HTMLResponse:
    return render(request, "sniffing/_update.html", p=profile)


@router.get("/count", response_class=HTMLResponse)
def count(request: Request, _user: CanRun) -> HTMLResponse:
    return render(request, "sniffing/_count.html")


@router.get("/{profile_id}/cell", response_class=HTMLResponse)
def cell(request: Request, profile_id: int, _user: CanRun) -> HTMLResponse:
    return _update(request, profile_id)


@router.post("/{profile_id}/start", response_class=HTMLResponse)
def start(request: Request, db: DbSession, profile_id: int, user: CanRun) -> HTMLResponse:
    profile = _get(db, profile_id)
    error = None
    try:
        service.manager_of(request.app).start(profile_id, profile.name, user.email)
    except service.SniffError as problem:
        error = problem.message
    response = _named(request, profile)
    if error:
        hx_toast(response, error, "error")
    return response


@router.post("/{profile_id}/stop", response_class=HTMLResponse)
def stop(request: Request, db: DbSession, profile_id: int, _user: CanRun) -> HTMLResponse:
    profile = _get(db, profile_id)
    error = None
    try:
        service.manager_of(request.app).stop(profile_id)
    except service.SniffError as problem:
        error = problem.message
    response = _named(request, profile)
    if error:
        hx_toast(response, error, "info")
    return response


# ----- the files of a profile (sniffing.download) -----

REASONS = {
    "user": ("Dừng tay", "green"),
    "browser-closed": ("Trình duyệt đóng", "amber"),
    "size": ("Đủ dung lượng, tự dừng", "amber"),
    "app-stop": ("App tắt", "amber"),
}


@dataclass(frozen=True)
class FileRow:
    name: str
    started: datetime | None
    duration: str
    entries: int
    dropped: int
    size: int
    started_by: str | None
    reason_text: str
    tone: str
    recording: bool


def _moment(text: str | None) -> datetime | None:
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None
    except ValueError:
        return None


def _duration(start: datetime | None, stop: datetime | None) -> str:
    if start is None or stop is None:
        return "—"
    seconds = max(0, int((stop - start).total_seconds()))
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours} giờ {minutes} phút"
    return f"{minutes} phút {seconds} giây" if minutes else f"{seconds} giây"


def _rows(request: Request, profile_id: int) -> list[FileRow]:
    info = sniff_info(request, profile_id)
    active = info.name if info is not None and info.recording else None
    rows = []
    for item in store.list_files(request.app.state.settings.data_dir, profile_id):
        start = _moment(item.started_at)
        if item.name == active:
            text, tone = "Đang ghi", "red"
        else:
            text, tone = REASONS.get(item.reason or "", ("Chưa chốt (app dừng giữa chừng)", "gray"))
        rows.append(
            FileRow(
                item.name,
                start,
                _duration(start, _moment(item.stopped_at)),
                item.entries,
                item.dropped,
                item.size,
                item.started_by,
                text,
                tone,
                item.name == active,
            )
        )
    return rows


def _panel(request: Request, profile: Profile) -> HTMLResponse:
    return render(
        request, "sniffing/_files.html", profile=profile, files=_rows(request, profile.id)
    )


def _recording_name(request: Request, profile_id: int) -> str | None:
    info = sniff_info(request, profile_id)
    return info.name if info is not None and info.recording else None


@router.get("/{profile_id}/files", response_class=HTMLResponse)
def files(request: Request, db: DbSession, profile_id: int, _user: CanDownload) -> HTMLResponse:
    return _panel(request, _get(db, profile_id))


@router.get("/{profile_id}/files/{name}")
def download(request: Request, profile_id: int, name: str, _user: CanDownload) -> Response:
    root = request.app.state.settings.data_dir
    path = store.resolve(root, profile_id, name)
    if path is None or name == _recording_name(request, profile_id):
        raise HTTPException(status_code=404)
    return FileResponse(
        path,
        media_type="application/x-ndjson",
        filename=f"profile-{profile_id}-{name}",
        headers={"Cache-Control": "no-store"},
    )


@router.post("/{profile_id}/files/delete-all", response_class=HTMLResponse)
def delete_all(
    request: Request, db: DbSession, profile_id: int, _user: CanDownload
) -> HTMLResponse:
    profile = _get(db, profile_id)
    root = request.app.state.settings.data_dir
    active = _recording_name(request, profile_id)
    deleted = 0
    for item in store.list_files(root, profile_id):
        if item.name != active:
            deleted += store.delete_file(root, profile_id, item.name)
    response = _panel(request, profile)
    message = f"Đã xóa {deleted} file."
    if active:
        message += " File đang ghi được giữ lại."
    return hx_toast(response, message, "success")


@router.post("/{profile_id}/files/{name}/delete", response_class=HTMLResponse)
def delete_one(
    request: Request, db: DbSession, profile_id: int, name: str, _user: CanDownload
) -> HTMLResponse:
    profile = _get(db, profile_id)
    root = request.app.state.settings.data_dir
    if name == _recording_name(request, profile_id):
        return hx_toast(_panel(request, profile), "Đang ghi, dừng sniff trước khi xóa.", "error")
    if not store.delete_file(root, profile_id, name):
        raise HTTPException(status_code=404)
    return hx_toast(_panel(request, profile), "Đã xóa file.", "success")
