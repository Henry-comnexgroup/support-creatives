"""Check a proxy: fetch our public IP through it, time it, look up the country offline."""

import asyncio
import ipaddress
import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Protocol
from urllib.parse import quote

import httpx2

logger = logging.getLogger(__name__)

TIMEOUT = "Hết thời gian chờ"
BAD_LOGIN_HTTP = "Sai tên đăng nhập hoặc mật khẩu proxy (407)"
BAD_LOGIN_SOCKS = "Sai tên đăng nhập hoặc mật khẩu proxy"
UNREACHABLE = "Không kết nối được tới proxy"
NO_IP = "Không đọc được IP trả về"
DIRECT_UNREACHABLE = "Không kết nối được dịch vụ kiểm tra IP"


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


def _explain(error: Exception, *, direct: bool = False) -> str:
    if direct:  # no proxy involved: never blame one
        return TIMEOUT if isinstance(error, httpx2.TimeoutException) else DIRECT_UNREACHABLE
    text = str(error).lower()
    if isinstance(error, httpx2.TimeoutException):
        return TIMEOUT
    if "407" in text:
        return BAD_LOGIN_HTTP
    if "auth" in text or "username" in text or "password" in text:
        return BAD_LOGIN_SOCKS
    return UNREACHABLE


async def check(
    proxy_url: str | None,
    *,
    url: str,
    timeout: float,
    geoip: CountryLookup | None,
    transport: httpx2.AsyncBaseTransport | None = None,
) -> CheckResult:
    """One GET to `url` through `proxy_url`, or straight from this machine when it is None.

    Never raises; failures come back as CheckResult.
    """
    direct = proxy_url is None
    started = time.perf_counter()
    try:
        async with httpx2.AsyncClient(
            proxy=proxy_url, timeout=timeout, transport=transport, trust_env=False
        ) as client:
            response = await client.get(url)
    except httpx2.HTTPError as error:
        return _failed(_explain(error, direct=direct))
    except (OSError, ValueError) as error:  # socket errors the transport does not wrap
        return _failed(_explain(error, direct=direct))
    latency_ms = round((time.perf_counter() - started) * 1000)

    if response.status_code == 407 and not direct:
        return _failed(BAD_LOGIN_HTTP)
    if response.status_code >= 500 and not direct:
        return _failed(f"Proxy trả lỗi HTTP {response.status_code}")
    if response.status_code >= 400:
        return _failed(f"Dịch vụ kiểm tra trả lỗi HTTP {response.status_code}")
    exit_ip = _read_ip(response)
    if exit_ip is None:
        return _failed(NO_IP)
    country = geoip.country_of(exit_ip) if geoip is not None else None
    return CheckResult(ok=True, exit_ip=exit_ip, country_code=country, latency_ms=latency_ms)


@dataclass(slots=True)
class CheckRun:
    """Progress of one background "check many" run (one at a time per app)."""

    total: int
    done: int = 0
    ok: int = 0
    failed: int = 0
    running: int = 0
    max_running: int = 0
    finished: bool = False
    reported: bool = False
    task: asyncio.Task[None] | None = field(default=None, repr=False)

    @property
    def percent(self) -> int:
        return round(100 * self.done / self.total) if self.total else 100


async def run_checks(
    run: CheckRun,
    items: list[tuple[int, str]],
    *,
    check_one: Callable[[str], Awaitable[CheckResult]],
    save: Callable[[int, CheckResult], Awaitable[None]],
    concurrency: int,
) -> None:
    """Check every (proxy id, proxy url), at most `concurrency` at once, saving each result."""
    gate = asyncio.Semaphore(concurrency)

    async def one(proxy_id: int, url: str) -> None:
        async with gate:
            run.running += 1
            run.max_running = max(run.max_running, run.running)
            try:
                result = await check_one(url)
            finally:
                run.running -= 1
            try:
                await save(proxy_id, result)
                ok = result.ok
            except Exception:  # keep the run going; the proxy keeps its previous result
                logger.exception("Could not save the check result of proxy %s", proxy_id)
                ok = False
            run.done += 1
            if ok:
                run.ok += 1
            else:
                run.failed += 1

    try:
        await asyncio.gather(*(one(proxy_id, url) for proxy_id, url in items))
    finally:
        run.finished = True


# ---------- guess the proxy type ----------

AUTO = "auto"
DETECT_ORDER = ("socks5", "http", "https")  # first one that works wins
NOT_DETECTED = "Không nhận diện được loại proxy (đã thử socks5, http, https)."


def endpoint_url(scheme: str, host: str, port: int, username: str, password: str) -> str:
    auth = f"{quote(username, safe='')}:{quote(password, safe='')}@" if username else ""
    return f"{scheme}://{auth}{host}:{port}"


async def detect_scheme(
    host: str,
    port: int,
    username: str,
    password: str,
    *,
    url: str,
    timeout: float,
    geoip: CountryLookup | None,
    schemes: tuple[str, ...] = DETECT_ORDER,
) -> tuple[str | None, CheckResult]:
    """Try every type at once; the first working one (in DETECT_ORDER) wins.

    Returns (scheme, its check result), or (None, the most telling failure) when none works.
    A wrong login (407) beats "cannot connect" in the failure: it says the type is probably right.
    """
    results = await asyncio.gather(
        *(
            check(
                endpoint_url(scheme, host, port, username, password),
                url=url,
                timeout=timeout,
                geoip=geoip,
            )
            for scheme in schemes
        )
    )
    for scheme, result in zip(schemes, results, strict=True):
        if result.ok:
            return scheme, result
    for result in results:
        if result.error in (BAD_LOGIN_HTTP, BAD_LOGIN_SOCKS):
            return None, result
    return None, _failed(NOT_DETECTED)
