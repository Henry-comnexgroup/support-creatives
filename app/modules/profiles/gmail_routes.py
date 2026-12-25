"""D34: the buttons profiles adds to /gmail (profiles.manage): make profiles for accounts."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import autosetup, fingerprint, service
from app.modules.profiles.permissions import PROFILES_MANAGE
from app.modules.proxies import service as proxy_service
from app.web.toast import hx_toast

router = APIRouter(prefix="/profiles", include_in_schema=False)
CanManage = Annotated[User, Depends(require(PROFILES_MANAGE))]
IdList = Annotated[list[int] | None, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"gmailChanged": True, "profilesChanged": True}
NO_LIVE_PROXY = "Chưa có proxy sống. Kiểm tra lại proxy ở trang Proxy rồi thử lại."


def _generator(request: Request) -> fingerprint.Generator | None:
    """Tests put a fake one here; None means Camoucat."""
    return getattr(request.app.state, "fingerprint_generator", None)


def _changed(message: str, tone: str) -> Response:
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, tone, extra=CHANGED)


@router.post("/from-gmail")
def from_gmail(request: Request, db: DbSession, user: CanManage, ids: IdList = None) -> Response:
    """A profile of its own, with a live proxy, for each chosen account that has none."""
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn tài khoản nào.", "error")
    result = autosetup.create_for_gmails(
        db, request.app.state.settings, user, ids, _generator(request)
    )
    message, tone = autosetup.summary(db, result)
    return _changed(message, tone)


def _refused(message: str) -> Response:
    return hx_toast(Response(status_code=409), message, "error")


@router.post("/{profile_id:int}/auto-proxy")
def auto_proxy(db: DbSession, _user: CanManage, profile_id: int) -> Response:
    """Give a profile without a proxy the live one the fewest profiles use."""
    profile = service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(status_code=404)
    if profile.proxy_id is not None:
        return _refused("Profile này đã có proxy.")
    proxy_id = autosetup.pick_proxies(autosetup.load_candidates(db), 1)[0]
    proxy = proxy_service.get_proxy(db, proxy_id) if proxy_id is not None else None
    if proxy is None:
        return _refused(NO_LIVE_PROXY)
    autosetup.attach_proxy(db, profile, proxy.id)
    return _changed(
        f"Đã gắn {autosetup.proxy_text(proxy)} cho profile “{profile.name}”.", "success"
    )
