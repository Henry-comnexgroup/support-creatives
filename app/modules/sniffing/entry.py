"""One recorded request (or WebSocket frame) as a plain dict, and the rules for what of it is kept.

Pure functions: the session reads the Playwright objects and passes plain values here, so every
rule can be tested without a browser.
"""

import base64
import re
from collections.abc import Mapping
from datetime import UTC, datetime

# Fetched only up to this many times the limit: a text body far over it is not read at all.
SKIP_FETCH_FACTOR = 4

_TEXT_TYPES = {
    "application/json",
    "application/javascript",
    "application/x-javascript",
    "application/ecmascript",
    "application/xml",
    "application/xhtml+xml",
    "application/x-www-form-urlencoded",
    "application/graphql",
    "application/x-ndjson",
    "image/svg+xml",
}
_TEXT_SUFFIXES = ("+json", "+xml")
_CHARSET = re.compile(r"charset\s*=\s*\"?([\w.:-]+)", re.IGNORECASE)


def iso(moment: datetime) -> str:
    """UTC time with milliseconds and a Z, e.g. 2026-12-25T10:00:01.120Z."""
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def lower_headers(headers: Mapping[str, str] | None) -> dict[str, str]:
    return {str(key).lower(): str(value) for key, value in (headers or {}).items()}


def mime_of(headers: Mapping[str, str]) -> str:
    """The media type of lower-cased headers, without parameters; empty when there is none."""
    return headers.get("content-type", "").split(";", 1)[0].strip().lower()


def is_textual(mime: str) -> bool:
    mime = mime.lower()
    return (
        mime.startswith("text/")
        or mime in _TEXT_TYPES
        or any(mime.endswith(s) for s in _TEXT_SUFFIXES)
    )


def size_of(headers: Mapping[str, str]) -> int | None:
    """Content-Length as a number, None when absent or not a number."""
    try:
        return int(headers["content-length"])
    except (KeyError, ValueError):
        return None


def body_policy(mime: str, size: int | None, limit: int) -> str:
    """'text' | 'omitted' | 'skip-fetch': whether to read a response body and how to store it."""
    if not is_textual(mime):
        return "omitted"
    if size is not None and size > limit * SKIP_FETCH_FACTOR:
        return "skip-fetch"
    return "text"


def _decode(raw: bytes, content_type: str) -> str:
    match = _CHARSET.search(content_type)
    try:
        return raw.decode(match.group(1) if match else "utf-8", errors="replace")
    except LookupError:  # an encoding name Python does not know
        return raw.decode("utf-8", errors="replace")


def _cut(text: str, limit: int) -> tuple[str, bool]:
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text, False
    return raw[:limit].decode("utf-8", errors="ignore"), True


def response_body(
    raw: bytes | None, headers: Mapping[str, str], limit: int, *, fetched: bool = True
) -> dict:
    """The body fields of a response entry.

    `raw` is None when the body could not be read (redirect, cancelled response, closed page);
    `fetched` is False when the body was deliberately not read (`body_policy` said so).
    """
    mime = mime_of(headers)
    size = len(raw) if raw is not None else size_of(headers)
    out: dict = {
        "mime": mime,
        "body": None,
        "body_encoding": "omitted",
        "body_size": size,
        "body_truncated": False,
    }
    policy = body_policy(mime, size, limit)
    if policy == "omitted" or not fetched or policy == "skip-fetch":
        return out
    if raw is None:
        out["body_encoding"] = "unavailable"
        return out
    out["body"], out["body_truncated"] = _cut(_decode(raw, headers.get("content-type", "")), limit)
    out["body_encoding"] = "text"
    return out


def post_data_fields(data: bytes | str | None, limit: int) -> dict:
    """`post_data` of a request: text kept (cut at `limit` bytes), binary payloads only measured."""
    out: dict = {"post_data": None, "post_data_truncated": False, "post_data_size": None}
    if data is None:
        return out
    if isinstance(data, str):
        out["post_data_size"] = len(data.encode("utf-8"))
        out["post_data"], out["post_data_truncated"] = _cut(data, limit)
        return out
    out["post_data_size"] = len(data)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return out
    out["post_data"], out["post_data_truncated"] = _cut(text, limit)
    return out


def build_entry(
    entry_id: int,
    *,
    started_at: datetime,
    duration_ms: int | None,
    method: str,
    url: str,
    resource_type: str,
    frame_url: str | None,
    request_headers: Mapping[str, str],
    post_data: bytes | str | None,
    response_status: int | None,
    response_status_text: str = "",
    response_headers: Mapping[str, str] | None = None,
    response_raw: bytes | None = None,
    body_fetched: bool = True,
    redirected_from: int | None = None,
    failure: str | None = None,
    limit: int,
) -> dict:
    """The dict written as one line. `response_status` None means the request got no response."""
    response = None
    if response_status is not None:
        headers = lower_headers(response_headers)
        body = response_body(response_raw, headers, limit, fetched=body_fetched)
        response = {
            "status": response_status,
            "status_text": response_status_text,
            "headers": headers,
            **body,
        }
    return {
        "type": "entry",
        "id": entry_id,
        "started_at": iso(started_at),
        "duration_ms": duration_ms,
        "method": method,
        "url": url,
        "resource_type": resource_type,
        "frame_url": frame_url,
        "request": {
            "headers": lower_headers(request_headers),
            **post_data_fields(post_data, limit),
        },
        "response": response,
        "redirected_from": redirected_from,
        "failure": failure,
    }


def frame_line(ws_id: int, direction: str, payload: str | bytes, at: datetime, limit: int) -> dict:
    """One `ws_frame` line: text frames kept as text, binary ones as base64, cut at `limit` bytes.

    `ws_id` is the `id` of the WebSocket's `entry` line; `direction` is "sent" or "received".
    """
    if isinstance(payload, str):
        raw = payload.encode("utf-8")
        body = payload if len(raw) <= limit else raw[:limit].decode("utf-8", errors="ignore")
        encoding = "text"
    else:
        raw = bytes(payload)
        body = base64.b64encode(raw[:limit]).decode("ascii")
        encoding = "base64"
    return {
        "type": "ws_frame",
        "ws_id": ws_id,
        "at": iso(at),
        "direction": direction,
        "payload": body,
        "payload_encoding": encoding,
        "payload_size": len(raw),
        "payload_truncated": len(raw) > limit,
    }


def ws_close_line(ws_id: int, at: datetime) -> dict:
    return {"type": "ws_close", "ws_id": ws_id, "at": iso(at)}


def ws_error_line(ws_id: int, at: datetime, error: str) -> dict:
    return {"type": "ws_error", "ws_id": ws_id, "at": iso(at), "error": error}
