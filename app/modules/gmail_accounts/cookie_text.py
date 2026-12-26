"""Read the Muse cookie pasted with an account (D38) into cookies Playwright's `add_cookies` takes.

Pure logic. Two forms are read:

- JSON: a list of cookies with a name, a value and a domain (or a url): what Playwright's
  `context.cookies()` gives, or what the Cookie-Editor and EditThisCookie extensions export
  (`expirationDate`, `hostOnly`, `sameSite` as `no_restriction` / `lax` / `strict` / `unspecified`).
  An object holding such a list under "cookies" is read too.
- A header string `name=value; name2=value2` (a leading `Cookie:` is dropped). It is one site's
  Cookie header and names no domain: a string holding any `hatch_*` cookie came from muse.ai, so
  all of it goes to .muse.ai (the user's choice, 2026-12-26: sellers export `hatch_sess=…; datr=…;
  dpr=…; wd=…`); any other string goes to .facebook.com. `__Host-*` cookies belong to the host
  muse.ai. Each is secure, SameSite=None and lasts a year, so a browser restart does not drop it.

Errors never repeat the pasted text: it is a secret.
"""

import json
from typing import Any

from app.modules.identity import clock

MAX_TEXT = 20_000
MAX_COOKIES = 200
YEAR = 365 * 24 * 3600
MUSE_URL = "https://muse.ai/"
MUSE_DOMAIN = ".muse.ai"
META_DOMAIN = ".facebook.com"
_SAME_SITE = {
    "none": "None",
    "no_restriction": "None",
    "lax": "Lax",
    "strict": "Strict",
    "unspecified": "Lax",
}

Cookie = dict[str, Any]


class CookieTextError(ValueError):
    """The pasted cookie cannot be read; the message says why, in Vietnamese, without the text."""


def _unreadable(why: str) -> CookieTextError:
    return CookieTextError(f"Không đọc được cookie: {why}.")


def _header_cookie(name: str, value: str, domain: str, expires: float) -> Cookie:
    cookie: Cookie = {"name": name, "value": value}
    if name.startswith("__Host-"):
        cookie["url"] = MUSE_URL  # a __Host- cookie has no Domain and the path /
    else:
        cookie["domain"] = domain
        cookie["path"] = "/"
    return cookie | {"expires": expires, "httpOnly": False, "secure": True, "sameSite": "None"}


def _from_muse(name: str) -> bool:
    return name.removeprefix("__Host-").removeprefix("__Secure-").startswith("hatch_")


def _from_header(text: str, now: float) -> list[Cookie]:
    if text[:7].lower() == "cookie:":
        text = text[7:]
    pairs: list[tuple[str, str]] = []
    for part in text.split(";"):
        part = part.strip()
        if not part:
            continue
        name, equals, value = part.partition("=")
        name = name.strip()
        if not equals or not name or any(ch.isspace() for ch in name):
            raise _unreadable("mỗi cookie phải có dạng tên=giá trị, ngăn nhau bằng dấu ;")
        pairs.append((name, value.strip()))
    domain = MUSE_DOMAIN if any(_from_muse(name) for name, _ in pairs) else META_DOMAIN
    return [_header_cookie(name, value, domain, now + YEAR) for name, value in pairs]


def _text(entry: dict[str, Any], key: str) -> str:
    value = entry.get(key)
    return value if isinstance(value, str) else ""


def _from_entry(entry: Any) -> Cookie:
    if not isinstance(entry, dict):
        raise _unreadable("JSON phải là danh sách cookie")
    name, domain, url = _text(entry, "name"), _text(entry, "domain"), _text(entry, "url")
    if not name or not isinstance(entry.get("value"), str):
        raise _unreadable("mỗi cookie trong JSON phải có name và value")
    if not domain and not url:
        raise _unreadable("mỗi cookie trong JSON phải có domain")
    cookie: Cookie = {"name": name, "value": entry["value"]}
    if domain:
        host_only = entry.get("hostOnly") is True
        cookie["domain"] = domain.lstrip(".") if host_only else domain
        cookie["path"] = _text(entry, "path") or "/"
    else:
        cookie["url"] = url
    expires = entry.get("expires", entry.get("expirationDate"))
    session = entry.get("session") is True
    number = isinstance(expires, int | float) and not isinstance(expires, bool)
    cookie["expires"] = expires if number and not session and expires > 0 else -1
    cookie["httpOnly"] = entry.get("httpOnly") is True
    cookie["secure"] = entry.get("secure") is True
    cookie["sameSite"] = _SAME_SITE.get(_text(entry, "sameSite").lower(), "Lax")
    return cookie


def _from_json(text: str) -> list[Cookie]:
    try:
        data = json.loads(text)
    except ValueError:
        raise _unreadable("JSON hỏng") from None
    if isinstance(data, dict) and isinstance(data.get("cookies"), list):
        data = data["cookies"]
    if not isinstance(data, list):
        raise _unreadable("JSON phải là danh sách cookie")
    return [_from_entry(entry) for entry in data]


def parse(text: str, now: float | None = None) -> list[Cookie]:
    """The cookies in `text`, ready for `context.add_cookies`. Raises CookieTextError."""
    text = text.strip()
    if len(text) > MAX_TEXT:
        raise CookieTextError(f"Cookie tối đa {MAX_TEXT:,} ký tự.".replace(",", "."))
    if not text:
        raise CookieTextError("Cookie trống.")
    when = clock.now().timestamp() if now is None else now
    cookies = _from_json(text) if text[0] in '[{"' else _from_header(text, when)
    if not cookies:
        raise CookieTextError("Cookie trống.")
    if len(cookies) > MAX_COOKIES:
        raise CookieTextError(f"Tối đa {MAX_COOKIES} cookie mỗi dòng.")
    return cookies
