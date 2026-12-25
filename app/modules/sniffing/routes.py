"""/sniff: start and stop a recording on a profile's running browser (sniffing.run)."""

from types import SimpleNamespace
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import service as profiles
from app.modules.profiles.models import Profile
from app.modules.sniffing import service
from app.modules.sniffing.permissions import SNIFFING_RUN
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/sniff", include_in_schema=False)
CanRun = Annotated[User, Depends(require(SNIFFING_RUN))]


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
