"""Pure ASGI middleware: load the session, then deny anything non-public to anonymous users."""

from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Receive, Scope, Send

from app.modules.identity import sessions
from app.modules.identity.models import User, UserSession
from app.modules.identity.service_roles import effective_permissions
from app.web.errors import wants_json

PUBLIC_PATHS = frozenset({"/login", "/healthz"})
PUBLIC_PREFIXES = ("/static/",)


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path.startswith(PUBLIC_PREFIXES)


def _load(app: FastAPI, token: str) -> tuple[User | None, UserSession | None, frozenset[str]]:
    with app.state.sessionmaker() as db:
        session = sessions.load_session(db, token)
        if session is None:
            return None, None, frozenset()
        sessions.touch(db, session)
        user = session.user
        permissions = effective_permissions(user)  # loads roles while the DB session is open
        return user, session, permissions


def unauthenticated(request: Request) -> Response:
    if request.headers.get("hx-request") == "true":
        return Response(status_code=401, headers={"HX-Redirect": "/login"})
    if wants_json(request):
        return JSONResponse({"detail": "Chưa đăng nhập"}, status_code=401)
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    return RedirectResponse(f"/login?next={quote(target, safe='/')}", status_code=303)


class AuthMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        user, session, permissions = None, None, frozenset[str]()
        token = request.cookies.get(sessions.COOKIE)
        if token:
            user, session, permissions = await run_in_threadpool(_load, scope["app"], token)
        state = scope.setdefault("state", {})
        state.update(user=user, session=session, permissions=permissions)

        if user is None and not is_public(scope["path"]):
            await unauthenticated(request)(scope, receive, send)
            return
        await self.app(scope, receive, send)
