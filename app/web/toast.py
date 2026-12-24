"""One-shot toast messages.

After a redirect: a short-lived cookie signed with SC_SECRET_KEY, read and deleted by render().
For HTMX requests: an HX-Trigger header that app.js turns into a toast.
"""

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any

from fastapi import Request, Response
from fastapi.responses import RedirectResponse

from app.config import Env

COOKIE = "sc_toast"
TONES = frozenset({"success", "error", "info"})


@dataclass(frozen=True, slots=True)
class Toast:
    message: str
    tone: str = "success"

    def __post_init__(self) -> None:
        if self.tone not in TONES:
            raise ValueError(f"Unknown toast tone: {self.tone}")


def _sign(payload: str, key: str) -> str:
    return hmac.new(key.encode(), payload.encode(), hashlib.sha256).hexdigest()


def encode(toast: Toast, key: str) -> str:
    data = json.dumps({"m": toast.message, "t": toast.tone}, ensure_ascii=False).encode()
    payload = base64.urlsafe_b64encode(data).decode().rstrip("=")
    return f"{payload}.{_sign(payload, key)}"


def decode(value: str, key: str) -> Toast | None:
    payload, _, signature = value.rpartition(".")
    if not payload or not hmac.compare_digest(signature, _sign(payload, key)):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        return Toast(str(data["m"]), str(data["t"]))
    except (ValueError, KeyError, TypeError):
        return None


def redirect_with_toast(
    request: Request, url: str, message: str, tone: str = "success"
) -> RedirectResponse:
    settings = request.app.state.settings
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(
        COOKIE,
        encode(Toast(message, tone), settings.secret_key),
        max_age=60,
        path="/",
        httponly=True,
        samesite="lax",
        secure=settings.env is Env.PROD,
    )
    return response


def hx_toast(
    response: Response,
    message: str,
    tone: str = "success",
    extra: dict[str, Any] | None = None,
) -> Response:
    toast = Toast(message, tone)
    events = {"sc:toast": {"message": toast.message, "tone": toast.tone}, **(extra or {})}
    # ensure_ascii keeps the header latin-1 safe; htmx decodes the \u escapes.
    response.headers["HX-Trigger"] = json.dumps(events, ensure_ascii=True)
    return response


def pop_toast(request: Request) -> tuple[Toast | None, bool]:
    """Return the pending toast (if valid) and whether a cookie must be cleared."""
    raw = request.cookies.get(COOKIE)
    if raw is None:
        return None, False
    return decode(raw, request.app.state.settings.secret_key), True
