"""/login and /logout."""

import hmac
import secrets
from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app.config import Env
from app.db import DbSession
from app.modules.identity import sessions
from app.modules.identity.bootstrap import has_users
from app.modules.identity.models import UserSession
from app.modules.identity.service_auth import LoginRejectedError, authenticate, safe_next
from app.web.render import render
from app.web.toast import redirect_with_toast

router = APIRouter(include_in_schema=False)

LOGIN_CSRF_COOKIE = "sc_login_csrf"
STALE_FORM = "Phiên làm việc của trang đăng nhập đã hết hạn. Vui lòng đăng nhập lại."
LOGIN_CSRF_LENGTH = len(secrets.token_urlsafe(32))


def _secure(request: Request) -> bool:
    return request.app.state.settings.env is Env.PROD


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _no_users_yet(request: Request) -> bool:
    with request.app.state.sessionmaker() as db:
        return not has_users(db)


def _login_page(
    request: Request,
    *,
    status_code: int = 200,
    error: str | None = None,
    email: str = "",
    next_url: str = "/",
) -> HTMLResponse:
    # Keep the token the browser already holds: a second GET /login (another tab, a favicon
    # redirect) must not invalidate the form that is already open.
    existing = request.cookies.get(LOGIN_CSRF_COOKIE, "")
    token = existing if len(existing) == LOGIN_CSRF_LENGTH else secrets.token_urlsafe(32)
    response = render(
        request,
        "identity/login.html",
        status_code=status_code,
        error=error,
        email=email,
        next_url=next_url,
        login_csrf=token,
        bootstrap_hint=_no_users_yet(request),
    )
    response.set_cookie(
        LOGIN_CSRF_COOKIE,
        token,
        max_age=3600,
        path="/login",
        httponly=True,
        samesite="lax",
        secure=_secure(request),
    )
    return response


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str | None = None) -> Response:
    if getattr(request.state, "user", None) is not None:
        return RedirectResponse(safe_next(next), status_code=303)
    return _login_page(request, next_url=safe_next(next))


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    db: DbSession,
    email: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    csrf_token: Annotated[str, Form()] = "",
    next_url: Annotated[str, Form(alias="next")] = "/",
) -> Response:
    next_url = safe_next(next_url)
    expected = request.cookies.get(LOGIN_CSRF_COOKIE, "")
    if not expected or not hmac.compare_digest(expected, csrf_token):
        return _login_page(
            request, status_code=400, error=STALE_FORM, email=email, next_url=next_url
        )
    try:
        user = authenticate(db, request.app.state.passwords, email, password, client_ip(request))
    except LoginRejectedError as rejected:
        return _login_page(
            request,
            status_code=429 if rejected.locked else 400,
            error=rejected.message,
            email=email,
            next_url=next_url,
        )
    settings = request.app.state.settings
    created = sessions.create_session(
        db,
        user,
        days=settings.session_days,
        ip=client_ip(request),
        user_agent=request.headers.get("user-agent", ""),
    )
    response = RedirectResponse(next_url, status_code=303)
    sessions.set_cookie(
        response, created.token, days=settings.session_days, secure=_secure(request)
    )
    response.delete_cookie(LOGIN_CSRF_COOKIE, path="/login")
    return response


@router.post("/logout")
def logout(request: Request, db: DbSession) -> Response:
    current = getattr(request.state, "session", None)
    if current is not None:
        row = db.get(UserSession, current.id)
        if row is not None:
            sessions.revoke(db, row)
    response = redirect_with_toast(request, "/login", "Bạn đã đăng xuất.", "info")
    sessions.clear_cookie(response, secure=_secure(request))
    return response
