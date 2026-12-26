"""D34: the buttons profiles adds to /gmail (profiles.manage): make profiles for accounts.

Work on one account checks the top proxies first (`autosetup.pick_live`, up to one check
timeout), so these routes are async and reach the database through the threadpool.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import Response
from starlette.concurrency import run_in_threadpool

from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import autosetup, fingerprint, service
from app.modules.profiles.permissions import PROFILES_MANAGE
from app.modules.profiles.service import ProfileFormError
from app.modules.proxies import service as proxy_service
from app.web.toast import hx_toast

router = APIRouter(prefix="/profiles", include_in_schema=False)
CanManage = Annotated[User, Depends(require(PROFILES_MANAGE))]
IdList = Annotated[list[int] | None, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"gmailChanged": True, "profilesChanged": True}
NO_LIVE_PROXY = (
    "Chưa có proxy sống còn chỗ. Kiểm tra lại hoặc thêm proxy ở trang Proxy rồi thử lại."
)


def _generator(request: Request) -> fingerprint.Generator | None:
    """Tests put a fake one here; None means Camoucat."""
    return getattr(request.app.state, "fingerprint_generator", None)


def _changed(message: str, tone: str) -> Response:
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, tone, extra=CHANGED)


def _refused(message: str) -> Response:
    return hx_toast(Response(status_code=409), message, "error")


@router.post("/from-gmail")
async def from_gmail(request: Request, user: CanManage, ids: IdList = None) -> Response:
    """A profile of its own, with a live proxy, for each chosen account that has none."""
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn tài khoản nào.", "error")
    state = request.app.state
    wanted = list(dict.fromkeys(ids))

    def needs_profile() -> bool:
        with state.sessionmaker() as db:
            return wanted[0] not in service.taken_gmail_ids(db)

    checked: int | autosetup.Unchecked | None = autosetup.UNCHECKED
    if len(wanted) == 1 and await run_in_threadpool(needs_profile):
        checked = await autosetup.pick_live(state)

    def make() -> tuple[str, str]:
        with state.sessionmaker() as db:
            result = autosetup.create_for_gmails(
                db, state.settings, user, wanted, _generator(request), checked=checked
            )
            return autosetup.summary(db, result)

    message, tone = await run_in_threadpool(make)
    return _changed(message, tone)


@router.post("/{profile_id:int}/auto-proxy")
async def auto_proxy(request: Request, _user: CanManage, profile_id: int) -> Response:
    """Give a profile without a proxy the live one the fewest profiles use (checked first)."""
    state = request.app.state

    def has_proxy() -> bool | None:
        with state.sessionmaker() as db:
            profile = service.get_profile(db, profile_id)
            return None if profile is None else profile.proxy_id is not None

    found = await run_in_threadpool(has_proxy)
    if found is None:
        raise HTTPException(status_code=404)
    if found:
        return _refused("Profile này đã có proxy.")
    proxy_id = await autosetup.pick_live(state)
    if proxy_id is None:
        return _refused(NO_LIVE_PROXY)

    def attach() -> str | None:
        with state.sessionmaker() as db:
            profile = service.get_profile(db, profile_id)
            proxy = proxy_service.get_proxy(db, proxy_id)
            if profile is None or proxy is None or profile.proxy_id is not None:
                return None  # changed meanwhile: leave it as the other person set it
            try:
                autosetup.attach_proxy(db, profile, proxy.id, state.settings.max_gmail_per_proxy)
            except ProfileFormError:  # filled up meanwhile by another save
                return None
            return f"Đã gắn {autosetup.proxy_text(proxy)} cho profile “{profile.name}”."

    message = await run_in_threadpool(attach)
    if message is None:
        return _refused("Profile này vừa được sửa ở nơi khác, tải lại trang rồi thử lại.")
    return _changed(message, "success")
