"""/xpaths: the list and history (xpaths.view); add, edit, delete, revert (xpaths.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.xpaths.models import XPath
from app.modules.xpaths.permissions import XPATHS_MANAGE, XPATHS_VIEW
from app.modules.xpaths.service import XPathFilter, find_xpath, groups, list_xpaths, updater_names
from app.pagination import parse_page
from app.web.render import render

router = APIRouter(prefix="/xpaths", include_in_schema=False)
CanView = Annotated[User, Depends(require(XPATHS_VIEW))]
CanManage = Annotated[User, Depends(require(XPATHS_MANAGE))]
TABLE_TARGET = "xpaths-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"xpathsChanged": True}


def list_context(db: Session, filters: XPathFilter, page_number: int) -> dict[str, Any]:
    page = list_xpaths(db, filters, page_number)
    return {
        "page": page,
        "params": filters.params(),
        "filters": filters,
        "group_options": [("", "Tất cả"), *((name, name) for name in groups(db))],
        "names": updater_names(db, page.items),
    }


@router.get("", response_class=HTMLResponse)
def xpaths_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    group: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, XPathFilter(q, group), parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "xpaths/_table.html", **context)
    return render(request, "xpaths/xpaths.html", **context)


def _get(db: Session, xpath_id: int) -> XPath:
    xpath = find_xpath(db, xpath_id)
    if xpath is None:
        raise HTTPException(status_code=404)
    return xpath
