"""/users: the list (users.view) and the admin actions in the side panel (users.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import Role, User
from app.modules.identity.permissions import USERS_MANAGE, USERS_VIEW
from app.modules.identity.service_users import (
    UserActionError,
    UserForm,
    UserFormError,
    admin_reset_password,
    create_user,
    list_users,
    lock_user,
    role_choices,
    unlock_user,
    update_user,
)
from app.pagination import parse_page
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/users", include_in_schema=False)
CanView = Annotated[User, Depends(require(USERS_VIEW))]
CanManage = Annotated[User, Depends(require(USERS_MANAGE))]
RoleKeys = Annotated[list[str] | None, Form()]
# htmx trigger names allow only [_$a-zA-Z0-9]: no ":" or "-" in event names used by hx-trigger
CHANGED = {"usersChanged": True}
NO_STORE = {"Cache-Control": "no-store"}
TABLE_TARGET = "users-table"
STATUS_OPTIONS = [("", "Tất cả"), ("active", "Hoạt động"), ("locked", "Đã khóa")]


def _all_roles(db: Session) -> list[Role]:
    return list(db.scalars(select(Role).order_by(Role.id)))


def list_context(db: Session, q: str, role: str, status: str, page: int) -> dict[str, Any]:
    roles = _all_roles(db)
    return {
        "page": list_users(db, q=q, role=role, status=status, page=page),
        "params": {"q": q, "role": role, "status": status},
        "q": q,
        "role": role,
        "status": status,
        "role_options": [("", "Tất cả nhóm"), *((r.key, r.name) for r in roles)],
        "status_options": STATUS_OPTIONS,
    }


@router.get("", response_class=HTMLResponse)
def users_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    role: str = "",
    status: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, q, role, status, parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "identity/_users_table.html", **context)
    return render(request, "identity/users.html", **context)


def _panel(
    request: Request,
    db: Session,
    form: UserForm,
    *,
    user: User | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return render(
        request,
        "identity/_user_panel.html",
        status_code=status_code,
        form=form,
        user=user,
        errors=errors or {},
        roles=role_choices(db),
    )


def _get_user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404)
    return user


def temporary_password_panel(
    request: Request, user: User, temporary: str, *, title: str, message: str, toast: str
) -> Response:
    response = render(
        request,
        "identity/_temp_password.html",
        headers=NO_STORE,
        user=user,
        temporary=temporary,
        title=title,
        message=message,
    )
    return hx_toast(response, toast, extra=CHANGED)


@router.get("/new", response_class=HTMLResponse)
def new_user_panel(request: Request, db: DbSession, _user: CanManage) -> HTMLResponse:
    return _panel(request, db, UserForm())


@router.post("", response_class=HTMLResponse)
def create_user_submit(
    request: Request,
    db: DbSession,
    _user: CanManage,
    name: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "",
    roles: RoleKeys = None,
) -> Response:
    form = UserForm(name, email, roles or [])
    try:
        user, temporary = create_user(db, request.app.state.passwords, form)
    except UserFormError as error:
        return _panel(request, db, form, errors=error.errors, status_code=422)
    return temporary_password_panel(
        request,
        user,
        temporary,
        title="Đã tạo tài khoản",
        message=f"Tài khoản {user.email} đã được tạo.",
        toast=f"Đã tạo tài khoản {user.email}.",
    )


@router.get("/{user_id}/edit", response_class=HTMLResponse)
def edit_user_panel(
    request: Request, db: DbSession, _user: CanManage, user_id: int
) -> HTMLResponse:
    user = _get_user(db, user_id)
    return _panel(request, db, UserForm.of(user), user=user)


@router.post("/{user_id}", response_class=HTMLResponse)
def update_user_submit(
    request: Request,
    db: DbSession,
    _user: CanManage,
    user_id: int,
    name: Annotated[str, Form()] = "",
    email: Annotated[str, Form()] = "",
    roles: RoleKeys = None,
) -> Response:
    user = _get_user(db, user_id)
    form = UserForm(name, email, roles or [])
    try:
        update_user(db, user, form)
    except UserFormError as error:
        return _panel(request, db, form, user=user, errors=error.errors, status_code=422)
    response = Response(headers={"HX-Reswap": "none"})
    return hx_toast(response, f"Đã lưu {user.email}.", extra={"sc:panel-close": True, **CHANGED})


def _refused(error: UserActionError) -> Response:
    return hx_toast(Response(status_code=409), error.message, "error")


@router.post("/{user_id}/reset-password", response_class=HTMLResponse)
def reset_password_submit(
    request: Request, db: DbSession, actor: CanManage, user_id: int
) -> Response:
    user = _get_user(db, user_id)
    try:
        temporary = admin_reset_password(db, request.app.state.passwords, user, actor)
    except UserActionError as error:
        return _refused(error)
    return temporary_password_panel(
        request,
        user,
        temporary,
        title="Đã đặt lại mật khẩu",
        message=f"Đã đặt lại mật khẩu của {user.email} và đăng xuất mọi phiên cũ.",
        toast=f"Đã đặt lại mật khẩu cho {user.email}.",
    )


@router.post("/{user_id}/lock")
def lock_submit(db: DbSession, actor: CanManage, user_id: int) -> Response:
    user = _get_user(db, user_id)
    try:
        lock_user(db, user, actor)
    except UserActionError as error:
        return _refused(error)
    return hx_toast(
        Response(headers={"HX-Reswap": "none"}),
        f"Đã khóa {user.email}.",
        extra={"sc:panel-close": True, **CHANGED},
    )


@router.post("/{user_id}/unlock")
def unlock_submit(db: DbSession, _actor: CanManage, user_id: int) -> Response:
    user = _get_user(db, user_id)
    unlock_user(db, user)
    return hx_toast(
        Response(headers={"HX-Reswap": "none"}),
        f"Đã mở khóa {user.email}.",
        extra={"sc:panel-close": True, **CHANGED},
    )
