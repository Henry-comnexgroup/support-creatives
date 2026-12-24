"""Read pasted account lines: `email`, a separator, then the password.

The separator is whichever of | : ; , or a tab comes first after the email, so a password may
contain any of them. Nothing else is read from a line; recovery data is added in the edit panel.
"""

import re
from dataclasses import dataclass, field

MAX_LINES = 5000
MAX_PASSWORD = 200
MAX_EMAIL = 254
SEPARATORS = "|:;,\t"
_LOCAL = re.compile(r"^[A-Za-z0-9._%+'-]{1,64}$")
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_DOMAIN = re.compile(rf"^{_LABEL}(?:\.{_LABEL})+$")


class AccountLineError(ValueError):
    """The line cannot be read; the message says why, in Vietnamese."""


@dataclass(frozen=True, slots=True)
class ParsedAccount:
    email: str
    password: str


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
    """(email part, password part): the line is cut at the first separator after the email."""
    text = line.strip()
    cut = next((i for i, char in enumerate(text) if char in SEPARATORS), None)
    if cut is None:
        return text.lower(), ""
    return text[:cut].strip().lower(), text[cut + 1 :].strip()


def label_of(line: str) -> str:
    """What may be shown back about a bad line: its email when that reads as one, else nothing.

    The part before the separator is only shown if it is an email, because a line with the two
    columns swapped has the password there.
    """
    email, _password = _split(line)
    return email if valid_email(email) else ""


def parse_line(line: str) -> ParsedAccount:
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
