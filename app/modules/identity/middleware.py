"""Pure ASGI middleware: load the session, then deny anything non-public to anonymous users."""

import hmac
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, Request, WebSocket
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


BEARER_REFUSED = "Token không hợp lệ hoặc đã hết hạn."
BEARER_FORBIDDEN = "Bạn không có quyền dùng tính năng này."

BearerVerifier = Callable[[FastAPI, str], tuple[User, frozenset[str]] | None]
"""(app, token) -> the token's user and their permissions, or None for a bad token."""


@dataclass(frozen=True, slots=True)
class BearerPath:
    verifier: BearerVerifier
    permission: str | None


def register_bearer_path(
    app: FastAPI, path: str, verifier: BearerVerifier, *, permission: str | None = None
) -> None:
    """Serve `path` (exactly) with `Authorization: Bearer <token>` instead of the session cookie.

    The cookie is ignored there and no CSRF token is asked (a browser cannot add the header by
    itself); a token never opens any other path. `permission`, when given, is required too.
    """
    _bearer_paths(app)[path] = BearerPath(verifier, permission)


def register_public_prefix(app: FastAPI, prefix: str) -> None:
    """Paths under `prefix` need no login (the route checks its own credential, e.g. a ticket)."""
    _public_prefixes(app).append(prefix)


def _bearer_paths(app: FastAPI) -> dict[str, BearerPath]:
    if not hasattr(app.state, "bearer_paths"):
        app.state.bearer_paths = {}
    return app.state.bearer_paths


def _public_prefixes(app: FastAPI) -> list[str]:
    if not hasattr(app.state, "public_prefixes"):
        app.state.public_prefixes = []
    return app.state.public_prefixes


def is_public(path: str, extra_prefixes: Sequence[str] = ()) -> bool:
    return (
        path in PUBLIC_PATHS
        or path.startswith(PUBLIC_PREFIXES)
        or path.startswith(tuple(extra_prefixes))
    )


def _bearer_refused() -> Response:
    return JSONResponse(
        {"detail": BEARER_REFUSED}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
    )


async def _serve_bearer(
    app: ASGIApp, bearer: BearerPath, scope: Scope, receive: Receive, send: Send
) -> None:
    scheme, _, token = Headers(scope=scope).get("authorization", "").partition(" ")
    token = token.strip()
    result = None
    if scheme.lower() == "bearer" and token:
        result = await run_in_threadpool(bearer.verifier, scope["app"], token)
    if result is None:
        await _bearer_refused()(scope, receive, send)
        return
    user, permissions = result
    if user.must_change_password:
        await JSONResponse({"detail": MUST_CHANGE}, status_code=403)(scope, receive, send)
        return
    if bearer.permission is not None and bearer.permission not in permissions:
        await JSONResponse({"detail": BEARER_FORBIDDEN}, status_code=403)(scope, receive, send)
        return
    scope.setdefault("state", {}).update(user=user, session=None, permissions=permissions)
    await app(scope, receive, send)


def _load(app: FastAPI, token: str) -> tuple[User | None, UserSession | None, frozenset[str]]:
    with app.state.sessionmaker() as db:
        session = sessions.load_session(db, token)
        if session is None:
            return None, None, frozenset()
        sessions.touch(db, session)
        user = session.user
        permissions = effective_permissions(user)  # loads roles while the DB session is open
        return user, session, permissions


async def websocket_identity(websocket: WebSocket) -> tuple[User | None, frozenset[str]]:
    """Who opens a WebSocket, from the session cookie (D37): AuthMiddleware lets WebSocket scopes
    through untouched, so a WebSocket route asks here before it accepts. A user who must change
    their password counts as not logged in."""
    token = websocket.cookies.get(sessions.COOKIE)
    if not token:
        return None, frozenset()
    user, _session, permissions = await run_in_threadpool(_load, websocket.app, token)
    if user is None or user.must_change_password:
        return None, frozenset()
    return user, permissions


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
        bearer = _bearer_paths(scope["app"]).get(scope["path"])
        if bearer is not None:
            await _serve_bearer(self.app, bearer, scope, receive, send)
            return
        request = Request(scope)
        user, session, permissions = None, None, frozenset[str]()
        token = request.cookies.get(sessions.COOKIE)
        if token:
            user, session, permissions = await run_in_threadpool(_load, scope["app"], token)
        state = scope.setdefault("state", {})
        state.update(user=user, session=session, permissions=permissions)

        public = is_public(scope["path"], _public_prefixes(scope["app"]))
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
