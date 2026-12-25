"""/xpaths: the list and history (xpaths.view); add, edit, delete, revert (xpaths.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.xpaths.models import XPath
from app.modules.xpaths.permissions import XPATHS_MANAGE, XPATHS_VIEW
from app.modules.xpaths.service import (
    RevisionNotFound,
    XPathFilter,
    XPathForm,
    XPathFormError,
    create_xpath,
    delete_xpath,
    find_xpath,
    groups,
    list_revisions,
    list_xpaths,
    propose_code,
    revert_xpath,
    update_xpath,
    updater_names,
)
from app.modules.xpaths.validation import XPathCodeError
from app.pagination import parse_page
from app.web.render import render
from app.web.toast import hx_toast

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


def _preview(db: Session, group: str, description: str) -> dict[str, str]:
    """What the read-only code field shows: the code to be issued, an error, or a hint."""
    if not group.strip():
        return {}
    try:
        return {"preview_code": propose_code(db, group.strip(), description)}
    except XPathCodeError as error:
        return {"preview_error": str(error)}


def _panel(
    request: Request,
    db: Session,
    form: XPathForm,
    *,
    xpath: XPath | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return render(
        request,
        "xpaths/_panel.html",
        status_code=status_code,
        form=form,
        group_names=groups(db),
        **_preview(db, form.group, form.description),
        xpath=xpath,
        errors=errors or {},
    )


def _done(message: str, tone: str = "success", *, close_panel: bool = True) -> Response:
    extra = {**CHANGED, "sc:panel-close": True} if close_panel else CHANGED
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, tone, extra=extra)


FormStr = Annotated[str, Form()]


@router.get("/new", response_class=HTMLResponse)
def new_panel(request: Request, db: DbSession, _user: CanManage) -> HTMLResponse:
    return _panel(request, db, XPathForm())


@router.get("/_code-preview", response_class=HTMLResponse)
def code_preview(
    request: Request, db: DbSession, _user: CanManage, group: str = "", description: str = ""
) -> HTMLResponse:
    return render(request, "xpaths/_code_preview.html", **_preview(db, group, description))


@router.post("", response_class=HTMLResponse)
def create(
    request: Request,
    db: DbSession,
    user: CanManage,
    group: FormStr = "",
    value: FormStr = "",
    description: FormStr = "",
) -> Response:
    form = XPathForm(group, value, description)
    try:
        xpath = create_xpath(db, user, form)
    except XPathFormError as error:
        return _panel(request, db, form, errors=error.errors, status_code=422)
    return _done(f"Đã thêm XPath {xpath.code}.")


@router.get("/{xpath_id:int}/edit", response_class=HTMLResponse)
def edit_panel(request: Request, db: DbSession, _user: CanManage, xpath_id: int) -> HTMLResponse:
    xpath = _get(db, xpath_id)
    return _panel(request, db, XPathForm(xpath.group, xpath.value, xpath.description), xpath=xpath)


@router.post("/{xpath_id:int}", response_class=HTMLResponse)
def update(
    request: Request,
    db: DbSession,
    user: CanManage,
    xpath_id: int,
    value: FormStr = "",
    description: FormStr = "",
) -> Response:
    xpath = _get(db, xpath_id)
    form = XPathForm(xpath.group, value, description)  # the code is never read from the request
    try:
        changed = update_xpath(db, user, xpath, form)
    except XPathFormError as error:
        return _panel(request, db, form, xpath=xpath, errors=error.errors, status_code=422)
    if not changed:
        return _done("Không có gì thay đổi.", "info")
    return _done(f"Đã lưu XPath {xpath.code}.")


@router.post("/{xpath_id:int}/delete")
def delete(db: DbSession, _user: CanManage, xpath_id: int) -> Response:
    xpath = _get(db, xpath_id)
    code = xpath.code
    delete_xpath(db, xpath)
    return _done(f"Đã xóa XPath {code}.", close_panel=False)


# ---------- history ----------


def _history(request: Request, db: Session, xpath: XPath) -> HTMLResponse:
    return render(request, "xpaths/_history.html", xpath=xpath, rows=list_revisions(db, xpath))


@router.get("/{xpath_id:int}/history", response_class=HTMLResponse)
def history_panel(request: Request, db: DbSession, _user: CanView, xpath_id: int) -> HTMLResponse:
    return _history(request, db, _get(db, xpath_id))


@router.post("/{xpath_id:int}/revert/{revision_id:int}", response_class=HTMLResponse)
def revert(
    request: Request, db: DbSession, user: CanManage, xpath_id: int, revision_id: int
) -> Response:
    xpath = _get(db, xpath_id)
    try:
        changed = revert_xpath(db, user, xpath, revision_id)
    except RevisionNotFound:
        raise HTTPException(status_code=404) from None
    except XPathFormError as error:  # an old value that the checks of today refuse
        return hx_toast(Response(status_code=409), next(iter(error.errors.values())), "error")
    response = _history(request, db, xpath)
    if not changed:
        return hx_toast(response, "Giá trị này đang được dùng, không có gì thay đổi.", "info")
    return hx_toast(response, f"Đã dùng lại giá trị cũ của {xpath.code}.", extra=CHANGED)
