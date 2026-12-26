"""/account: my details, my sessions, my password."""

from typing import Annotated, Any

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity import sessions
from app.modules.identity.deps import CurrentUser
from app.modules.identity.models import User, UserSession
from app.modules.identity.passwords import PasswordPolicyError, check_policy
from app.modules.identity.service_users import validate_name
from app.web.render import render
from app.web.toast import redirect_with_toast

router = APIRouter(prefix="/account", include_in_schema=False)


def _me(db: Session, user: User) -> User:
    me = db.get(User, user.id)
    if me is None:  # deleted between the middleware and here
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return me


def _current_session(db: Session, request: Request) -> UserSession:
    row = db.get(UserSession, request.state.session.id)
    if row is None:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return row


def _account_context(db: Session, request: Request, me: User) -> dict[str, Any]:
    user_sessions = list(
        db.scalars(
            select(UserSession)
            .where(UserSession.user_id == me.id)
            .order_by(UserSession.last_seen_at.desc())
        )
    )
    return {
        "me": me,
        "user_sessions": user_sessions,
        "current_session_id": request.state.session.id,
        "name_value": me.name,
        "name_error": None,
    }


@router.get("", response_class=HTMLResponse)
def account_page(request: Request, db: DbSession, user: CurrentUser) -> HTMLResponse:
    return render(request, "identity/account.html", **_account_context(db, request, _me(db, user)))


@router.post("", response_class=HTMLResponse)
def update_name(
    request: Request, db: DbSession, user: CurrentUser, name: Annotated[str, Form()] = ""
) -> Response:
    me = _me(db, user)
    try:
        me.name = validate_name(name)
    except ValueError as error:
        context = _account_context(db, request, me) | {"name_value": name, "name_error": str(error)}
        return render(request, "identity/account.html", status_code=400, **context)
    db.commit()
    return redirect_with_toast(request, "/account", "Đã lưu tên.")


@router.post("/sessions/revoke-others")
def revoke_other_sessions(request: Request, db: DbSession, user: CurrentUser) -> Response:
    count = sessions.revoke_others(db, _current_session(db, request))
    return redirect_with_toast(request, "/account", f"Đã đăng xuất {count} phiên khác.")


@router.get("/password", response_class=HTMLResponse)
def password_page(request: Request, user: CurrentUser) -> HTMLResponse:
    return render(request, "identity/password.html", errors={}, forced=user.must_change_password)


@router.post("/password", response_class=HTMLResponse)
def change_password(
    request: Request,
    db: DbSession,
    user: CurrentUser,
    current_password: Annotated[str, Form()] = "",
    new_password: Annotated[str, Form()] = "",
    confirm_password: Annotated[str, Form()] = "",
) -> Response:
    passwords = request.app.state.passwords
    me = _me(db, user)
    errors: dict[str, str] = {}
    if not passwords.verify(current_password, me.password_hash):
        errors["current_password"] = "Mật khẩu hiện tại không đúng."  # noqa: S105 - message
    else:
        try:
            check_policy(new_password, email=me.email, current=current_password)
        except PasswordPolicyError as error:
            errors["new_password"] = str(error)
        if not errors and new_password != confirm_password:
            errors["confirm_password"] = "Mật khẩu nhập lại không khớp."  # noqa: S105 - message
    if errors:
        return render(
            request,
            "identity/password.html",
            status_code=400,
            errors=errors,
            forced=me.must_change_password,
        )
    was_forced = me.must_change_password
    me.password_hash = passwords.hash(new_password)
    me.must_change_password = False
    db.commit()
    sessions.revoke_others(db, _current_session(db, request))
    return redirect_with_toast(request, "/" if was_forced else "/account", "Đã đổi mật khẩu.")
