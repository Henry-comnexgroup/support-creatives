"""TOTP codes (RFC 6238: HMAC-SHA1, 6 digits, 30 seconds) with the standard library only.

The key never leaves the server; Google Authenticator keys are base32 text.
"""

import base64
import binascii
import hashlib
import hmac
import re
import struct
import time
from dataclasses import dataclass

PERIOD = 30
DIGITS = 6


class TotpSecretError(ValueError):
    """The key cannot be used; the message says why, in Vietnamese."""


@dataclass(frozen=True, slots=True)
class TotpCode:
    code: str
    seconds_left: int


def now() -> float:
    """The one place this module reads the clock, so tests can move it."""
    return time.time()


def _key(secret: str) -> bytes:
    return base64.b32decode(secret + "=" * (-len(secret) % 8))


def normalize(secret: str) -> str:
    """Upper-case base32 without spaces, dashes or padding; raises TotpSecretError if unusable."""
    cleaned = re.sub(r"[\s-]", "", secret).upper().rstrip("=")
    if not cleaned:
        raise TotpSecretError("Khóa 2FA đang trống.")
    if not re.fullmatch(r"[A-Z2-7]+", cleaned):
        raise TotpSecretError("Khóa 2FA chỉ gồm chữ cái A-Z và số 2-7 (dạng base32).")
    try:
        _key(cleaned)
    except binascii.Error:
        raise TotpSecretError(
            "Khóa 2FA chưa đủ độ dài, kiểm tra xem có chép thiếu không."
        ) from None
    return cleaned


def code(secret: str, at: float | None = None) -> str:
    """The 6-digit code valid at `at` (seconds since the epoch; now by default)."""
    moment = now() if at is None else at
    digest = hmac.new(_key(secret), struct.pack(">Q", int(moment) // PERIOD), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{number % 10**DIGITS:0{DIGITS}d}"


def seconds_left(at: float | None = None) -> int:
    """Seconds until the current code changes: 30 right at the start of a period, 1 at the end."""
    moment = now() if at is None else at
    return PERIOD - int(moment) % PERIOD


def current(secret: str, at: float | None = None) -> TotpCode:
    """Code and remaining seconds from one reading of the clock, so they always agree."""
    moment = now() if at is None else at
    return TotpCode(code(secret, moment), seconds_left(moment))
