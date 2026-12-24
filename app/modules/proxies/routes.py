"""/proxies: the list (proxies.view); create, edit, import, check, delete (proxies.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.proxies.models import SCHEMES
from app.modules.proxies.permissions import PROXIES_MANAGE, PROXIES_VIEW
from app.modules.proxies.service import ProxyFilter, country_codes, list_proxies
from app.pagination import parse_page
from app.web.render import render

router = APIRouter(prefix="/proxies", include_in_schema=False)
CanView = Annotated[User, Depends(require(PROXIES_VIEW))]
CanManage = Annotated[User, Depends(require(PROXIES_MANAGE))]
TABLE_TARGET = "proxies-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"proxiesChanged": True}
STATUS_OPTIONS = [
    ("", "Tất cả"),
    ("ok", "Hoạt động"),
    ("error", "Lỗi"),
    ("unchecked", "Chưa kiểm tra"),
]
SCHEME_OPTIONS = [("", "Tất cả"), *((s, s) for s in SCHEMES)]


def list_context(db: Session, filters: ProxyFilter, page: int) -> dict[str, Any]:
    return {
        "page": list_proxies(db, filters, page),
        "params": filters.params(),
        "filters": filters,
        "status_options": STATUS_OPTIONS,
        "scheme_options": SCHEME_OPTIONS,
        "country_options": [("", "Tất cả"), *((c, c) for c in country_codes(db))],
    }


@router.get("", response_class=HTMLResponse)
def proxies_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    status: str = "",
    scheme: str = "",
    country: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, ProxyFilter(q, status, scheme, country), parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "proxies/_table.html", **context)
    return render(request, "proxies/proxies.html", **context)
