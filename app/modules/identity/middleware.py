"""Pure ASGI middleware: load the session, then deny anything non-public to anonymous users."""

import hmac
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.modules.identity import sessions
from app.modules.identity.models import User, UserSession
from app.modules.identity.service_roles import effective_permissions
from app.web.errors import wants_json
from app.web.render import render
from app.web.toast import hx_toast

PUBLIC_PATHS = frozenset({"/login", "/healthz", "/favicon.ico"})
PUBLIC_PREFIXES = ("/static/",)
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
MAX_FORM_BYTES = 1_000_000
FORCED_CHANGE_ALLOWED = frozenset({"/account/password", "/logout"})
MUST_CHANGE = "Bạn phải đổi mật khẩu trước khi tiếp tục."
CSRF_REFUSED = "Yêu cầu bị từ chối vì thiếu mã bảo vệ (CSRF). Hãy tải lại trang rồi thử lại."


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


def password_change_required(request: Request) -> Response:
    if request.headers.get("hx-request") == "true":
        return Response(status_code=403, headers={"HX-Redirect": "/account/password"})
    if wants_json(request):
        return JSONResponse({"detail": MUST_CHANGE}, status_code=403)
    return RedirectResponse("/account/password", status_code=303)


def csrf_refused(request: Request) -> Response:
    if request.headers.get("hx-request") == "true":
        return hx_toast(Response(status_code=403), CSRF_REFUSED, "error")
    if wants_json(request):
        return JSONResponse({"detail": CSRF_REFUSED}, status_code=403)
    return render(request, "errors/403.html", status_code=403, message=CSRF_REFUSED)


async def _read_body(receive: Receive, limit: int) -> bytes | None:
    """The whole request body, or None once it grows past `limit` bytes."""
    chunks: list[bytes] = []
    size = 0
    while True:
        message = await receive()
        if message["type"] != "http.request":
            break
        chunk = message.get("body", b"")
        size += len(chunk)
        if size > limit:
            return None
        chunks.append(chunk)
        if not message.get("more_body", False):
            break
    return b"".join(chunks)


def _replay(body: bytes, receive: Receive) -> Receive:
    """Hand the already-read body to the route, then fall back to the real channel."""
    sent = False

    async def replay() -> Message:
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await receive()

    return replay


async def check_csrf(scope: Scope, receive: Receive, expected: str) -> tuple[bool, Receive]:
    """Token from the X-CSRF-Token header, or from an urlencoded form's csrf_token field."""
    headers = Headers(scope=scope)
    header = headers.get("x-csrf-token")
    if header is not None:
        return hmac.compare_digest(header, expected), receive
    if not headers.get("content-type", "").startswith("application/x-www-form-urlencoded"):
        return False, receive  # multipart and JSON must send the header
    body = await _read_body(receive, MAX_FORM_BYTES)
    if body is None:
        return False, receive
    token = parse_qs(body.decode("ascii", "replace")).get("csrf_token", [""])[0]
    return hmac.compare_digest(token, expected), _replay(body, receive)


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

        public = is_public(scope["path"])
        if user is None and not public:
            await unauthenticated(request)(scope, receive, send)
            return
        if (
            user is not None
            and user.must_change_password
            and not public
            and scope["path"] not in FORCED_CHANGE_ALLOWED
        ):
            await password_change_required(request)(scope, receive, send)
            return
        if session is not None and not public and scope["method"] in UNSAFE_METHODS:
            ok, receive = await check_csrf(scope, receive, session.csrf_token)
            if not ok:
                await csrf_refused(request)(scope, receive, send)
                return
        await self.app(scope, receive, send)
