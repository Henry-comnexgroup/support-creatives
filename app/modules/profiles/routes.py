"""/profiles: the list (profiles.view); add, edit, clone, delete, regenerate (profiles.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import service
from app.modules.profiles.models import OS_LABELS, OSES
from app.modules.profiles.permissions import PROFILES_MANAGE, PROFILES_VIEW
from app.modules.profiles.service import ProfileFilter
from app.pagination import parse_page
from app.web.render import render

router = APIRouter(prefix="/profiles", include_in_schema=False)
CanView = Annotated[User, Depends(require(PROFILES_VIEW))]
CanManage = Annotated[User, Depends(require(PROFILES_MANAGE))]
TABLE_TARGET = "profiles-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"profilesChanged": True}
OS_OPTIONS = [("", "Tất cả"), *((key, OS_LABELS[key]) for key in OSES)]
PROXY_OPTIONS = [
    ("", "Tất cả"),
    ("has", "Có proxy"),
    ("none", "Chưa có proxy"),
    ("error", "Proxy lỗi"),
]


def list_context(db: Session, filters: ProfileFilter, page_number: int) -> dict[str, Any]:
    return {
        "page": service.list_profiles(db, filters, page_number),
        "params": filters.params(),
        "filters": filters,
        "os_options": OS_OPTIONS,
        "proxy_options": PROXY_OPTIONS,
        "extensions": service.row_extensions(),
    }


@router.get("", response_class=HTMLResponse)
def profiles_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    os: str = "",
    proxy: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, ProfileFilter(q, os, proxy), parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "profiles/_table.html", **context)
    return render(request, "profiles/profiles.html", **context)
