"""Short-lived links for files: Claude Code runs `curl` on them, so the token never sits in a shell.

A ticket is `base64url(json payload) + "." + base64url(HMAC-SHA256)`, keyed from SC_SECRET_KEY
under a label of its own. Upload tickets last 10 minutes and take up to 10 files; download tickets
last 15 minutes and name one file.
"""

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

UPLOAD_LIFETIME = timedelta(minutes=10)
UPLOAD_MAX_FILES = 10
DOWNLOAD_LIFETIME = timedelta(minutes=15)
KINDS = ("up", "down")
REFUSED = "Link đã hết hạn hoặc không hợp lệ. Hãy xin link mới."
_LABEL = b"support-creatives/mcp-ticket/v1"


class TicketError(ValueError):
    def __init__(self, message: str = REFUSED) -> None:
        super().__init__(message)
        self.message = message


@dataclass(frozen=True, slots=True)
class Ticket:
    kind: str
    user_id: int
    media_id: int | None
    expires_at: datetime
    nonce: str


def _key(secret: str) -> bytes:
    return hmac.new(secret.encode(), _LABEL, hashlib.sha256).digest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _sign(secret: str, payload: str) -> str:
    return _b64(hmac.new(_key(secret), payload.encode("ascii"), hashlib.sha256).digest())


def _issue(secret: str, kind: str, user_id: int, media_id: int | None, expires: datetime) -> str:
    body = {"k": kind, "u": user_id, "e": int(expires.timestamp()), "n": secrets.token_urlsafe(9)}
    if media_id is not None:
        body["m"] = media_id
    payload = _b64(json.dumps(body, separators=(",", ":"), sort_keys=True).encode())
    return f"{payload}.{_sign(secret, payload)}"


def issue_upload(secret: str, *, user_id: int, now: datetime) -> str:
    return _issue(secret, "up", user_id, None, now + UPLOAD_LIFETIME)


def issue_download(secret: str, *, user_id: int, media_id: int, now: datetime) -> str:
    return _issue(secret, "down", user_id, media_id, now + DOWNLOAD_LIFETIME)


def read(secret: str, raw: str, kind: str, *, now: datetime) -> Ticket:
    """The ticket behind `raw`, if it is ours, of this kind and not expired; else TicketError."""
    payload, dot, signature = raw.partition(".")
    if not dot or not payload or not hmac.compare_digest(signature, _sign(secret, payload)):
        raise TicketError
    try:
        body = json.loads(_unb64(payload))
        ticket = Ticket(
            kind=str(body["k"]),
            user_id=int(body["u"]),
            media_id=int(body["m"]) if "m" in body else None,
            expires_at=datetime.fromtimestamp(int(body["e"]), UTC),
            nonce=str(body["n"]),
        )
    except (ValueError, KeyError, TypeError, binascii.Error):
        raise TicketError from None
    if ticket.kind != kind or ticket.expires_at <= now:
        raise TicketError
    return ticket


class UploadCounter:
    """How many files each upload ticket took; held in memory (a restart forgets, the 10 minutes
    still hold). Thread-safe: uploads run in the thread pool."""

    def __init__(self) -> None:
        self.counts: dict[str, tuple[int, datetime]] = {}
        self._lock = threading.Lock()

    def take(self, ticket: Ticket, *, now: datetime) -> bool:
        with self._lock:
            for nonce, (_, expires) in list(self.counts.items()):
                if expires <= now:
                    del self.counts[nonce]
            used, _ = self.counts.get(ticket.nonce, (0, ticket.expires_at))
            if used >= UPLOAD_MAX_FILES:
                return False
            self.counts[ticket.nonce] = (used + 1, ticket.expires_at)
            return True
