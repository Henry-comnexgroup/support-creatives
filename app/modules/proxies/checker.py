"""Check a proxy: fetch our public IP through it, time it, look up the country offline."""

import ipaddress
import json
import time
from dataclasses import dataclass
from typing import Protocol

import httpx2

TIMEOUT = "Hết thời gian chờ"
BAD_LOGIN_HTTP = "Sai tên đăng nhập hoặc mật khẩu proxy (407)"
BAD_LOGIN_SOCKS = "Sai tên đăng nhập hoặc mật khẩu proxy"
UNREACHABLE = "Không kết nối được tới proxy"
NO_IP = "Không đọc được IP trả về"


class CountryLookup(Protocol):
    def country_of(self, ip: str) -> str | None: ...


@dataclass(frozen=True, slots=True)
class CheckResult:
    ok: bool
    exit_ip: str | None = None
    country_code: str | None = None
    latency_ms: int | None = None
    error: str | None = None


def _failed(error: str) -> CheckResult:
    return CheckResult(ok=False, error=error)


def _read_ip(response: httpx2.Response) -> str | None:
    text = response.text.strip()
    try:
        data = json.loads(text)
        candidate = str(data.get("ip", "")) if isinstance(data, dict) else ""
    except ValueError:
        candidate = text
    try:
        return str(ipaddress.ip_address(candidate.strip()))
    except ValueError:
        return None


def _explain(error: Exception) -> str:
    text = str(error).lower()
    if isinstance(error, httpx2.TimeoutException):
        return TIMEOUT
    if "407" in text:
        return BAD_LOGIN_HTTP
    if "auth" in text or "username" in text or "password" in text:
        return BAD_LOGIN_SOCKS
    return UNREACHABLE


async def check(
    proxy_url: str,
    *,
    url: str,
    timeout: float,
    geoip: CountryLookup | None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> CheckResult:
    """One GET to `url` through `proxy_url`. Never raises; failures come back as CheckResult."""
    started = time.perf_counter()
    try:
        async with httpx2.AsyncClient(
            proxy=proxy_url, timeout=timeout, transport=transport, trust_env=False
        ) as client:
            response = await client.get(url)
    except httpx2.HTTPError as error:
        return _failed(_explain(error))
    except (OSError, ValueError) as error:  # socket errors the transport does not wrap
        return _failed(_explain(error))
    latency_ms = round((time.perf_counter() - started) * 1000)

    if response.status_code == 407:
        return _failed(BAD_LOGIN_HTTP)
    if response.status_code >= 500:
        return _failed(f"Proxy trả lỗi HTTP {response.status_code}")
    if response.status_code >= 400:
        return _failed(f"Dịch vụ kiểm tra trả lỗi HTTP {response.status_code}")
    exit_ip = _read_ip(response)
    if exit_ip is None:
        return _failed(NO_IP)
    country = geoip.country_of(exit_ip) if geoip is not None else None
    return CheckResult(ok=True, exit_ip=exit_ip, country_code=country, latency_ms=latency_ms)
