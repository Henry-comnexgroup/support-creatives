"""/roles: roles and the permissions they grant (roles.manage)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import Role, User
from app.modules.identity.permissions import ROLES_MANAGE
from app.modules.identity.service_roles import (
    RoleActionError,
    RoleForm,
    RoleFormError,
    create_role,
    delete_role,
    permission_groups,
    roles_with_counts,
    update_role,
)
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/roles", include_in_schema=False)
CanManage = Annotated[User, Depends(require(ROLES_MANAGE))]
PermissionKeys = Annotated[list[str] | None, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]: no ":" or "-" in event names used by hx-trigger
CHANGED = {"rolesChanged": True}
TABLE_TARGET = "roles-table"


def _get_role(db: Session, role_id: int) -> Role:
    role = db.get(Role, role_id)
    if role is None:
        raise HTTPException(status_code=404)
    return role


def _panel(
    request: Request,
    db: Session,
    form: RoleForm,
    *,
    role: Role | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return render(
        request,
        "identity/_role_panel.html",
        status_code=status_code,
        form=form,
        role=role,
        errors=errors or {},
        permission_groups=permission_groups(db),
    )


def _done(message: str) -> Response:
    return hx_toast(
        Response(headers={"HX-Reswap": "none"}), message, extra={"sc:panel-close": True, **CHANGED}
    )


def _refused(error: RoleActionError) -> Response:
    return hx_toast(Response(status_code=409), error.message, "error")


@router.get("", response_class=HTMLResponse)
def roles_page(request: Request, db: DbSession, _user: CanManage) -> HTMLResponse:
    template = (
        "identity/_roles_table.html"
        if request.headers.get("hx-target") == TABLE_TARGET
        else "identity/roles.html"
    )
    return render(request, template, rows=roles_with_counts(db))


@router.get("/new", response_class=HTMLResponse)
def new_role_panel(request: Request, db: DbSession, _user: CanManage) -> HTMLResponse:
    return _panel(request, db, RoleForm())


@router.post("", response_class=HTMLResponse)
def create_role_submit(
    request: Request,
    db: DbSession,
    _user: CanManage,
    name: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    permissions: PermissionKeys = None,
) -> Response:
    form = RoleForm(name, description, permissions or [])
    try:
        role = create_role(db, form)
    except RoleFormError as error:
        return _panel(request, db, form, errors=error.errors, status_code=422)
    return _done(f"Đã tạo nhóm {role.name}.")


@router.get("/{role_id}/edit", response_class=HTMLResponse)
def edit_role_panel(
    request: Request, db: DbSession, _user: CanManage, role_id: int
) -> HTMLResponse:
    role = _get_role(db, role_id)
    return _panel(request, db, RoleForm.of(role), role=role)


@router.post("/{role_id}", response_class=HTMLResponse)
def update_role_submit(
    request: Request,
    db: DbSession,
    _user: CanManage,
    role_id: int,
    name: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    permissions: PermissionKeys = None,
) -> Response:
    role = _get_role(db, role_id)
    form = RoleForm(name, description, permissions or [])
    try:
        update_role(db, role, form)
    except RoleActionError as error:
        return _refused(error)
    except RoleFormError as error:
        return _panel(request, db, form, role=role, errors=error.errors, status_code=422)
    return _done(f"Đã lưu nhóm {role.name}.")


@router.post("/{role_id}/delete")
def delete_role_submit(db: DbSession, _user: CanManage, role_id: int) -> Response:
    role = _get_role(db, role_id)
    name = role.name
    try:
        delete_role(db, role)
    except RoleActionError as error:
        return _refused(error)
    return _done(f"Đã xóa nhóm {name}.")
