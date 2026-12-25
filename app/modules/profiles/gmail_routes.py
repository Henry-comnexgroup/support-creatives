"""D34: the buttons profiles adds to /gmail (profiles.manage): make profiles for accounts."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import Response

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import autosetup, fingerprint
from app.modules.profiles.permissions import PROFILES_MANAGE
from app.web.toast import hx_toast

router = APIRouter(prefix="/profiles", include_in_schema=False)
CanManage = Annotated[User, Depends(require(PROFILES_MANAGE))]
IdList = Annotated[list[int] | None, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"gmailChanged": True, "profilesChanged": True}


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
