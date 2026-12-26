"""The cookies a Muse login exports: which to keep, the session check, encryption. Pure logic.

The list keeps Playwright's `context.cookies()` shape (name, value, domain, path, expires, httpOnly,
secure, sameSite), which TOOL-MUSE's `parse_cookies` reads as it is.
"""

import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from app.crypto import Cipher

KEEP_DOMAINS = ("muse.ai", "meta.com", "facebook.com")
SESSION_COOKIE = "hatch_sess"
VERIFIED_COOKIE = "hatch_vml"  # good sessions carry it; held ones lack it (D37 notes)
CHECKPOINT_COOKIE = "__Host-hatch_checkpoint_resume"  # Meta holds the account at a checkpoint
NO_SESSION = f"Không có cookie {SESSION_COOKIE} sau khi đăng nhập Muse"

Cookie = dict[str, Any]


class CookieError(ValueError):
    """The export has no Muse session; the service turns it into a failed login."""


def _kept(domain: str) -> bool:
    host = domain.lstrip(".").lower()
    return any(host == keep or host.endswith("." + keep) for keep in KEEP_DOMAINS)


def _host(cookie: Cookie) -> str:
    """The cookie's domain, or the host of its url (a pasted __Host- cookie has a url, D38)."""
    if domain := str(cookie.get("domain", "")):
        return domain
    return urlsplit(str(cookie.get("url", ""))).hostname or ""


def keep(cookies: list[Cookie]) -> list[Cookie]:
    """Only the cookies of muse.ai, meta.com and facebook.com (and their subdomains), unchanged."""
    return [cookie for cookie in cookies if _kept(_host(cookie))]


def require_session(cookies: list[Cookie]) -> None:
    if not any(cookie.get("name") == SESSION_COOKIE for cookie in cookies):
        raise CookieError(NO_SESSION)


@dataclass(frozen=True, slots=True)
class CookieFlags:
    """The marks a Muse login leaves in its cookies, read by name only (never the values)."""

    session: bool
    vml: bool
    checkpoint: bool


def flags(cookies: list[Cookie]) -> CookieFlags:
    names = {cookie.get("name") for cookie in cookies}
    return CookieFlags(
        session=SESSION_COOKIE in names,
        vml=VERIFIED_COOKIE in names,
        checkpoint=CHECKPOINT_COOKIE in names,
    )


def export(cookies: list[Cookie]) -> list[Cookie]:
    """What a login keeps: the three domains, and a session cookie among them."""
    kept = keep(cookies)
    require_session(kept)
    return kept


def encrypt(cipher: Cipher, cookies: list[Cookie]) -> str:
    return cipher.encrypt(json.dumps(cookies, ensure_ascii=False, separators=(",", ":")))


def decrypt(cipher: Cipher, token: str) -> list[Cookie]:
    return json.loads(cipher.decrypt(token)) if token else []
