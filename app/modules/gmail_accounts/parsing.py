"""Read pasted account lines: `email`, a separator, then the password; or, with three `|` or
more, `email|password|code|cookie` (D38).

Two columns: the separator is the first one after the email: one of | : ; , with any spaces
around it, or a run of spaces or tabs (D35: sellers paste `email  password`). The password is the
rest of the line, so it may contain any of them.

Four columns (D38, what sellers paste with a Muse cookie): cut at the first three `|`; the cookie
is the rest of the line, so it may hold `|`, but the password may not. The code (kind unknown) is
kept as it is; the cookie must read (cookie_text) or be empty.

Three columns (D38, the user's file of 2026-12-26): exactly two `|`, an email first and a cookie
last (two cookies or more, or JSON) read as `email|password|cookie`. Any other line with two `|`
reads as two columns, so a password holding `|` stays whole. Recovery data is added in the edit
panel.
"""

import re
from dataclasses import dataclass, field

from app.modules.gmail_accounts.cookie_text import CookieTextError
from app.modules.gmail_accounts.cookie_text import parse as parse_cookie

MAX_LINES = 5000
MAX_PASSWORD = 200
MAX_EMAIL = 254
MAX_CODE = 500
FOUR_COLUMNS = 3  # this many `|` make a line `email|password|code|cookie`
_SEPARATOR = re.compile(r"\s*[|:;,]\s*|\s+")
_LOCAL = re.compile(r"^[A-Za-z0-9._%+'-]{1,64}$")
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_DOMAIN = re.compile(rf"^{_LABEL}(?:\.{_LABEL})+$")


class AccountLineError(ValueError):
    """The line cannot be read; the message says why, in Vietnamese."""


@dataclass(frozen=True, slots=True)
class ParsedAccount:
    email: str
    password: str
    code: str = field(default="", repr=False)  # D38
    cookie: str = field(default="", repr=False)  # D38: as pasted


@dataclass(slots=True)
class ParseResult:
    items: list[tuple[int, ParsedAccount]] = field(default_factory=list)
    errors: list[tuple[int, str, str]] = field(default_factory=list)  # (line no, label, reason)


def valid_email(value: str) -> bool:
    if not value or len(value) > MAX_EMAIL or value.count("@") != 1:
        return False
    local, domain = value.split("@")
    return bool(_LOCAL.match(local)) and bool(_DOMAIN.match(domain))


def _split(line: str) -> tuple[str, str]:
    """(email part, password part): the line is cut at the first separator after the email.

    `a@x.org  p#1`, `a@x.org | p#1` and `a@x.org:p#1` read the same. An email holds no space or
    separator character, so the first match always ends the email.
    """
    text = line.strip()
    match = _SEPARATOR.search(text)
    if match is None:
        return text.lower(), ""
    return text[: match.start()].lower(), text[match.end() :].strip()


def label_of(line: str) -> str:
    """What may be shown back about a bad line: its email when that reads as one, else nothing.

    The part before the separator is only shown if it is an email, because a line with the two
    columns swapped has the password there.
    """
    email, _password = _split(line)
    return email if valid_email(email) else ""


def _four_columns(line: str) -> ParsedAccount:
    email, password, code, cookie = (part.strip() for part in line.strip().split("|", 3))
    email = email.lower()
    if not valid_email(email):
        raise AccountLineError("Email không hợp lệ. Dòng 4 cột dạng email|mật khẩu|mã|cookie.")
    if not password:
        raise AccountLineError("Thiếu mật khẩu. Dòng 4 cột dạng email|mật khẩu|mã|cookie.")
    if len(password) > MAX_PASSWORD:
        raise AccountLineError(f"Mật khẩu tối đa {MAX_PASSWORD} ký tự.")
    if len(code) > MAX_CODE:
        raise AccountLineError(f"Mã tối đa {MAX_CODE} ký tự.")
    if cookie:
        try:
            parse_cookie(cookie)
        except CookieTextError as error:
            raise AccountLineError(str(error)) from None
    return ParsedAccount(email, password, code, cookie)


def _three_columns(line: str) -> ParsedAccount | None:
    """`email|password|cookie` when the first column is an email and the last one a cookie (two
    or more, or JSON); None when the line is not one, and it reads as two columns."""
    email, password, cookie = (part.strip() for part in line.strip().split("|", 2))
    email = email.lower()
    if not valid_email(email) or not cookie:
        return None
    try:
        cookies = parse_cookie(cookie)
    except CookieTextError:
        return None
    if len(cookies) < 2 and cookie[0] not in "[{":  # one name=value may well be a password
        return None
    if not password:
        raise AccountLineError("Thiếu mật khẩu. Dòng 3 cột dạng email|mật khẩu|cookie.")
    if len(password) > MAX_PASSWORD:
        raise AccountLineError(f"Mật khẩu tối đa {MAX_PASSWORD} ký tự.")
    return ParsedAccount(email, password, "", cookie)


def parse_line(line: str) -> ParsedAccount:
    if line.count("|") >= FOUR_COLUMNS:
        return _four_columns(line)
    if line.count("|") == FOUR_COLUMNS - 1 and (three := _three_columns(line)) is not None:
        return three
    email, password = _split(line)
    if not valid_email(email):
        raise AccountLineError("Email không hợp lệ. Mỗi dòng dạng email|mật khẩu.")
    if not password:
        raise AccountLineError("Thiếu mật khẩu. Mỗi dòng dạng email|mật khẩu.")
    if len(password) > MAX_PASSWORD:
        raise AccountLineError(f"Mật khẩu tối đa {MAX_PASSWORD} ký tự.")
    return ParsedAccount(email, password)


def parse_many(text: str) -> ParseResult:
    lines = [
        (number, line.strip())
        for number, line in enumerate(text.splitlines(), start=1)
        if line.strip() and not line.strip().startswith("#")
    ]
    if len(lines) > MAX_LINES:
        raise AccountLineError(f"Tối đa {MAX_LINES:,} dòng mỗi lần.".replace(",", "."))
    result = ParseResult()
    for number, line in lines:
        try:
            result.items.append((number, parse_line(line)))
        except AccountLineError as error:
            result.errors.append((number, label_of(line), str(error)))
    return result
