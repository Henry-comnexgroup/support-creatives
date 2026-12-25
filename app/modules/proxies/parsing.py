"""Read proxy lines as providers hand them out.

host:port
host:port:user:pass
user:pass@host:port
scheme://[user:pass@]host:port      (user and password may be percent-encoded)
"""

import re
from dataclasses import dataclass, field
from urllib.parse import unquote

from app.modules.proxies.checker import AUTO
from app.modules.proxies.models import SCHEMES

MAX_LINES = 5000
FORMATS_HINT = (
    "Sai định dạng. Dùng host:port, host:port:user:pass, user:pass@host:port "
    "hoặc scheme://user:pass@host:port."
)
_SCHEME = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*)://(.*)$")
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_HOSTNAME = re.compile(rf"^(?=.{{1,253}}$){_LABEL}(?:\.{_LABEL})*$")


class ProxyLineError(ValueError):
    """The line cannot be read; the message says why, in Vietnamese."""


@dataclass(frozen=True, slots=True)
class ParsedProxy:
    scheme: str
    host: str
    port: int
    username: str = ""
    password: str = ""


@dataclass(slots=True)
class ParseResult:
    items: list[tuple[int, ParsedProxy]] = field(default_factory=list)
    errors: list[tuple[int, str, str]] = field(default_factory=list)  # (line no, line, reason)


def valid_host(host: str) -> bool:
    if re.fullmatch(r"[\d.]+", host):
        parts = host.split(".")
        return len(parts) == 4 and all(p.isdigit() and int(p) <= 255 for p in parts)
    return bool(_HOSTNAME.match(host))


def _port(raw: str) -> int:
    if not raw.isdigit() or not 1 <= int(raw) <= 65535:
        raise ProxyLineError("Cổng phải là số từ 1 đến 65535.")
    return int(raw)


def parse_line(line: str, default_scheme: str = "http") -> ParsedProxy:
    rest = line.strip()
    scheme = default_scheme
    encoded = False
    if match := _SCHEME.match(rest):
        scheme, rest, encoded = match.group(1).lower(), match.group(2), True
        if scheme == AUTO:  # "auto" is only a form default, a line must name a real type
            raise ProxyLineError("Loại proxy không hỗ trợ: auto (chỉ nhận http, https, socks5).")
    if scheme not in (*SCHEMES, AUTO):
        raise ProxyLineError(f"Loại proxy không hỗ trợ: {scheme} (chỉ nhận http, https, socks5).")

    username = password = ""
    if "@" in rest:
        credentials, _, endpoint = rest.rpartition("@")
        if ":" not in credentials:
            raise ProxyLineError("Thiếu mật khẩu sau tên đăng nhập.")
        username, _, password = credentials.partition(":")
        parts = endpoint.split(":")
        if len(parts) != 2:
            raise ProxyLineError(FORMATS_HINT)
        host, raw_port = parts
    else:
        parts = rest.split(":")
        if len(parts) == 2:
            host, raw_port = parts
        elif len(parts) >= 4:
            host, raw_port, username, password = parts[0], parts[1], parts[2], ":".join(parts[3:])
        else:
            raise ProxyLineError(FORMATS_HINT)

    if encoded:
        username, password = unquote(username), unquote(password)
    if not valid_host(host):
        raise ProxyLineError(f"Host không hợp lệ: {host}")
    port = _port(raw_port)
    if bool(username) != bool(password):
        raise ProxyLineError("Thiếu mật khẩu sau tên đăng nhập.")
    return ParsedProxy(scheme, host.lower(), port, username, password)


def parse_many(text: str, default_scheme: str) -> ParseResult:
    lines = [
        (number, line.strip())
        for number, line in enumerate(text.splitlines(), start=1)
        if line.strip() and not line.strip().startswith("#")
    ]
    if len(lines) > MAX_LINES:
        raise ProxyLineError(f"Tối đa {MAX_LINES:,} dòng mỗi lần.".replace(",", "."))
    result = ParseResult()
    for number, line in lines:
        try:
            result.items.append((number, parse_line(line, default_scheme)))
        except ProxyLineError as error:
            result.errors.append((number, line, str(error)))
    return result
