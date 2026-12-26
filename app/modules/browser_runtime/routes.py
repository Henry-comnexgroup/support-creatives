"""/browser: open and close a profile's browser (browser.run), and the cell that shows its state."""

import time
from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request, WebSocket
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.browser_runtime import service, stream
from app.modules.browser_runtime.permissions import BROWSER_RUN
from app.modules.browser_runtime.runtime import RunState
from app.modules.identity.deps import require
from app.modules.identity.middleware import websocket_identity
from app.modules.identity.models import User
from app.modules.profiles import service as profiles
from app.modules.profiles.models import Profile
from app.modules.profiles.permissions import PROFILES_VIEW
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/browser", include_in_schema=False)
CanRun = Annotated[User, Depends(require(BROWSER_RUN))]
CanView = Annotated[User, Depends(require(PROFILES_VIEW))]
IdList = Annotated[list[int] | None, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"profilesChanged": True, "browserChanged": True}
BUSY = "Profile đang mở"


def run_state(request: Request, profile_id: int) -> RunState | None:
    """The state of a profile's browser. Never starts the runtime just to draw a table."""
    runtime = getattr(request.app.state, "browser_runtime", None)
    return runtime.status(profile_id) if runtime is not None else None


def running_count(request: Request) -> int:
    runtime = getattr(request.app.state, "browser_runtime", None)
    return len(runtime.running_ids()) if runtime is not None else 0


def _get(db: Session, profile_id: int) -> Profile:
    profile = profiles.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(status_code=404)
    return profile


def _update(request: Request, profile: Profile) -> HTMLResponse:
    return render(request, "runtime/_update.html", p=profile)


@router.get("/count", response_class=HTMLResponse)
def count(request: Request, _user: CanView) -> HTMLResponse:
    return render(request, "runtime/_count.html")


@router.post("/open-many")
def open_many(request: Request, user: CanRun, ids: IdList = None) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn profile nào.", "error")
    queued = sum(service.open_profile(request.app, i, user.name) for i in dict.fromkeys(ids))
    skipped = len(dict.fromkeys(ids)) - queued
    message = f"Đã đưa {queued} profile vào hàng đợi mở."
    if skipped:
        message += f" Bỏ qua {skipped} profile đang mở."
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, "info", extra=CHANGED)


@router.post("/close-many")
def close_many(request: Request, _user: CanRun, ids: IdList = None) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn profile nào.", "error")
    closing = sum(service.close_profile(request.app, i) for i in dict.fromkeys(ids))
    message = f"Đang tắt {closing} profile."
    if closing < len(dict.fromkeys(ids)):
        message += " Các profile còn lại không chạy."
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, "info", extra=CHANGED)


@router.get("/{profile_id}/cell", response_class=HTMLResponse)
def cell(request: Request, db: DbSession, profile_id: int, _user: CanView) -> HTMLResponse:
    response = _update(request, _get(db, profile_id))
    state = run_state(request, profile_id)
    if state is None or state.state not in ("starting", "stopping"):
        # the polling is over: tell the other columns (they follow the browser) to look again
        response.headers["HX-Trigger"] = "browserChanged"
    return response


@router.get("/{profile_id}/screen", response_class=HTMLResponse)
def screen(request: Request, db: DbSession, profile_id: int, _user: CanRun) -> HTMLResponse:
    """Right-hand panel: a screenshot of the running browser, its address and title."""
    profile = _get(db, profile_id)
    runtime = getattr(request.app.state, "browser_runtime", None)
    info = runtime.page_info(profile_id) if runtime is not None else None
    return render(request, "runtime/_screen.html", p=profile, info=info, stamp=time.time_ns())


@router.get("/{profile_id}/screen.png")
def screen_png(request: Request, db: DbSession, profile_id: int, _user: CanRun) -> Response:
    """The picture is taken on request and never written to disk."""
    _get(db, profile_id)
    runtime = getattr(request.app.state, "browser_runtime", None)
    image = runtime.screenshot(profile_id) if runtime is not None else None
    if image is None:
        raise HTTPException(status_code=404)
    return Response(image, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.post("/{profile_id}/open", response_class=HTMLResponse)
def open_browser(request: Request, db: DbSession, profile_id: int, user: CanRun) -> HTMLResponse:
    profile = _get(db, profile_id)
    queued = service.open_profile(request.app, profile_id, user.name)
    response = _update(request, profile)
    if not queued:
        hx_toast(response, BUSY, "info")
    return response


@router.post("/{profile_id}/close", response_class=HTMLResponse)
def close_browser(request: Request, db: DbSession, profile_id: int, _user: CanRun) -> HTMLResponse:
    profile = _get(db, profile_id)
    stopping = service.close_profile(request.app, profile_id)
    response = _update(request, profile)
    if not stopping:
        hx_toast(response, "Trình duyệt không chạy", "info")
    return response


# ----- D37: stream -----


@router.get("/{profile_id}/view", response_class=HTMLResponse)
def view(request: Request, db: DbSession, profile_id: int, _user: CanRun) -> HTMLResponse:
    """The stream browser full page (noVNC). Says so when the profile has no stream to show."""
    profile = _get(db, profile_id)
    runtime = getattr(request.app.state, "browser_runtime", None)
    streaming = runtime is not None and runtime.stream_port(profile_id) is not None
    return render(request, "runtime/view.html", p=profile, streaming=streaming)


@router.websocket("/{profile_id}/stream")
async def stream_socket(websocket: WebSocket, profile_id: int) -> None:
    """noVNC's bytes to and from the profile's x11vnc. Checks everything before it accepts."""
    user, permissions = await websocket_identity(websocket)
    if user is None:
        await websocket.close(code=stream.NOT_LOGGED_IN)
        return
    if BROWSER_RUN not in permissions or not stream.same_origin(websocket):
        await websocket.close(code=stream.FORBIDDEN)
        return
    runtime = getattr(websocket.app.state, "browser_runtime", None)
    port = runtime.stream_port(profile_id) if runtime is not None else None
    if port is None:
        await websocket.close(code=stream.NOT_STREAMING)
        return
    await websocket.accept(subprotocol=stream.subprotocol(websocket))
    stream.logger.info("Stream of profile %s opened by user %s", profile_id, user.id)
    try:
        await stream.pump(websocket, port)
    except OSError:
        stream.logger.warning("Stream of profile %s: x11vnc did not answer", profile_id)
        await websocket.close(code=stream.NOT_STREAMING)
    finally:
        stream.logger.info("Stream of profile %s closed", profile_id)
