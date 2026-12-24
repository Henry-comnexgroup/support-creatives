"""HTML error pages inside the shell; JSON for API-style clients."""

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.web.render import render
from app.web.toast import hx_toast

FALLBACK_500 = (
    '<!doctype html><html lang="vi"><meta charset="utf-8"><title>Lỗi máy chủ</title>'
    "<p>Đã có lỗi xảy ra. Vui lòng thử lại sau.</p></html>"
)


def wants_json(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return request.url.path == "/healthz" or (
        "application/json" in accept and "text/html" not in accept
    )


async def _http_error(request: Request, exc: StarletteHTTPException) -> Response:
    if request.url.path.startswith("/static/"):
        return PlainTextResponse("Not Found", status_code=exc.status_code)
    if exc.status_code not in (403, 404) or wants_json(request):
        return await http_exception_handler(request, exc)
    if exc.status_code == 403:
        message = exc.detail if isinstance(exc.detail, str) else "Bạn không có quyền."
        if request.headers.get("hx-request") == "true":
            return hx_toast(Response(status_code=403), message, "error")
        return render(request, "errors/403.html", status_code=403, message=message)
    return render(request, "errors/404.html", status_code=404, path=request.url.path)


async def _server_error(request: Request, exc: Exception) -> Response:
    # Starlette re-raises after this handler, so uvicorn still logs the traceback.
    if wants_json(request):
        return JSONResponse({"detail": "Lỗi máy chủ"}, status_code=500)
    try:
        return render(request, "errors/500.html", status_code=500)
    except Exception:  # the page itself failed (template, database...)
        return HTMLResponse(FALLBACK_500, status_code=500)


def install(app: FastAPI) -> None:
    app.add_exception_handler(StarletteHTTPException, _http_error)
    app.add_exception_handler(Exception, _server_error)
