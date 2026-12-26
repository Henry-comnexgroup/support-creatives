"""Proxies: create, edit, delete, import; Playwright settings and usage for other modules."""

import asyncio
import ipaddress
import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any
from urllib.parse import quote

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.crypto import Cipher
from app.modules.identity import clock
from app.modules.proxies.checker import (
    AUTO,
    NOT_DETECTED,
    CheckResult,
    detect_scheme,
    endpoint_url,
)
from app.modules.proxies.models import SCHEMES, STATUSES, Proxy
from app.modules.proxies.parsing import ParsedProxy, ParseResult, parse_many, valid_host
from app.pagination import Page, paginate
from app.text import search_key

logger = logging.getLogger(__name__)

UsageCounter = Callable[[Session, int], int]
_usage_counters: list[UsageCounter] = []
GmailCounter = Callable[[Session, "Iterable[int] | None"], dict[int, int]]
_gmail_counters: list[GmailCounter] = []


class ProxyFormError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


class ProxyActionError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(slots=True)
class ProxyForm:
    name: str = ""
    scheme: str = "http"
    host: str = ""
    port: str = ""
    username: str = ""
    password: str = ""  # never pre-filled; blank on edit keeps the stored one
    notes: str = ""

    @classmethod
    def of(cls, proxy: Proxy) -> "ProxyForm":
        return cls(
            proxy.name, proxy.scheme, proxy.host, str(proxy.port), proxy.username, "", proxy.notes
        )


@dataclass(slots=True)
class ImportResult:
    added: int = 0
    duplicates: int = 0
    errors: list[tuple[int, str, str]] = field(default_factory=list)  # (line no, line, reason)


# ---------- usage by other modules ----------


def register_usage_counter(counter: UsageCounter) -> Callable[[], None]:
    """profiles registers how many profiles use a proxy; returns a function that unregisters it."""
    _usage_counters.append(counter)
    return lambda: _usage_counters.remove(counter)


def usage_count(db: Session, proxy_id: int) -> int:
    return sum(counter(db, proxy_id) for counter in _usage_counters)


def register_gmail_counter(counter: GmailCounter) -> Callable[[], None]:
    """profiles registers how many Gmail accounts reach each proxy (antidetect-audit F2)."""
    _gmail_counters.append(counter)
    return lambda: _gmail_counters.remove(counter)


def gmail_counts(db: Session, proxy_ids: Iterable[int] | None = None) -> dict[int, int]:
    """Proxy id -> Gmail accounts reaching it; proxies none reaches are left out."""
    ids = None if proxy_ids is None else list(proxy_ids)
    counts: dict[int, int] = {}
    for counter in _gmail_counters:
        for proxy_id, count in counter(db, ids).items():
            counts[proxy_id] = counts.get(proxy_id, 0) + count
    return counts


@dataclass(frozen=True, slots=True)
class GmailNote:
    """What the proxy page says about the Gmail on a proxy (antidetect-audit F2)."""

    gmail: int
    over: bool  # more than SC_MAX_GMAIL_PER_PROXY
    neighbours: list[str]  # other proxies of its exit IP's /24 that carry Gmail


def gmail_notes(db: Session, proxies: Iterable[Proxy], cap: int) -> dict[int, GmailNote]:
    """A note for each proxy shown: its Gmail, over the cap or not, and its /24 neighbours."""
    counts = gmail_counts(db)
    by_subnet: dict[str, list[Proxy]] = {}
    for holder in get_proxies(db, list(counts)).values():
        if subnet := subnet_of(holder.exit_ip):
            by_subnet.setdefault(subnet, []).append(holder)
    notes: dict[int, GmailNote] = {}
    for proxy in proxies:
        gmail = counts.get(proxy.id, 0)
        subnet = subnet_of(proxy.exit_ip)
        neighbours = [
            other.label
            for other in sorted(by_subnet.get(subnet, []) if subnet else [], key=lambda o: o.id)
            if other.id != proxy.id
        ]
        notes[proxy.id] = GmailNote(gmail, gmail > cap, neighbours)
    return notes


def subnet_of(ip: str | None) -> str | None:
    """The block an exit IP belongs to: its /24 (IPv4) or /64 (IPv6); None without a valid IP.

    Sites link accounts by the block as well as by the address (antidetect-audit F2).
    """
    try:
        address = ipaddress.ip_address((ip or "").strip())
    except ValueError:
        return None
    prefix = 24 if address.version == 4 else 64
    return str(ipaddress.ip_network(f"{address}/{prefix}", strict=False))


# ---------- secrets and connection details ----------


def reveal_password(cipher: Cipher, proxy: Proxy) -> str:
    return cipher.decrypt(proxy.password_encrypted) if proxy.password_encrypted else ""


def playwright_proxy(proxy: Proxy, cipher: Cipher) -> dict[str, str]:
    """The proxy settings Playwright/Camoucat expect."""
    settings = {"server": proxy.endpoint}
    if proxy.username:
        settings |= {"username": proxy.username, "password": reveal_password(cipher, proxy)}
    return settings


def proxy_url(proxy: Proxy, cipher: Cipher) -> str:
    """scheme://user:pass@host:port with the credentials percent-encoded (for the checker)."""
    if not proxy.username:
        return proxy.endpoint
    user = quote(proxy.username, safe="")
    password = quote(reveal_password(cipher, proxy), safe="")
    return f"{proxy.scheme}://{user}:{password}@{proxy.host}:{proxy.port}"


# ---------- create / edit / delete ----------


def get_proxies(db: Session, proxy_ids: Iterable[int]) -> dict[int, Proxy]:
    """The proxies that exist among these ids, by id."""
    wanted = list(set(proxy_ids))
    return {proxy.id: proxy for proxy in db.scalars(select(Proxy).where(Proxy.id.in_(wanted)))}


def get_proxy(db: Session, proxy_id: int) -> Proxy | None:
    return db.get(Proxy, proxy_id)


def _duplicate(
    db: Session, scheme: str, host: str, port: int, username: str, exclude: int | None
) -> bool:
    stmt = select(Proxy.id).where(
        Proxy.scheme == scheme, Proxy.host == host, Proxy.port == port, Proxy.username == username
    )
    if exclude is not None:
        stmt = stmt.where(Proxy.id != exclude)
    return db.scalar(stmt) is not None


def _clean(db: Session, form: ProxyForm, proxy: Proxy | None) -> dict[str, object]:
    errors: dict[str, str] = {}
    name, host = form.name.strip(), form.host.strip().lower()
    username, notes = form.username.strip(), form.notes.strip()
    if len(name) > 100:
        errors["name"] = "Tên tối đa 100 ký tự."
    if form.scheme not in SCHEMES:
        errors["scheme"] = "Loại proxy không hỗ trợ."
    if not valid_host(host):
        errors["host"] = "Host không hợp lệ."
    port = int(form.port) if form.port.strip().isdigit() else 0
    if not 1 <= port <= 65535:
        errors["port"] = "Cổng phải là số từ 1 đến 65535."
    if len(username) > 255:
        errors["username"] = "Tên đăng nhập tối đa 255 ký tự."
    has_stored_password = bool(proxy and proxy.username and proxy.password_encrypted)
    if form.password and not username:
        errors["username"] = "Có mật khẩu thì phải có tên đăng nhập."
    elif username and not form.password and not has_stored_password:
        errors["password"] = "Nhập mật khẩu cho tên đăng nhập này."  # noqa: S105 - message
    if len(notes) > 500:
        errors["notes"] = "Ghi chú tối đa 500 ký tự."
    if not errors and _duplicate(
        db, form.scheme, host, port, username, proxy.id if proxy else None
    ):
        errors["host"] = "Proxy này đã có trong danh sách."
    if errors:
        raise ProxyFormError(errors)
    return {
        "name": name,
        "scheme": form.scheme,
        "host": host,
        "port": port,
        "username": username,
        "notes": notes,
    }


def create_proxy(db: Session, cipher: Cipher, form: ProxyForm) -> Proxy:
    values = _clean(db, form, None)
    proxy = Proxy(
        **values, password_encrypted=cipher.encrypt(form.password) if form.password else ""
    )
    db.add(proxy)
    db.commit()
    return proxy


def update_proxy(db: Session, cipher: Cipher, proxy: Proxy, form: ProxyForm) -> None:
    values = _clean(db, form, proxy)
    for key, value in values.items():
        setattr(proxy, key, value)
    if not proxy.username:
        proxy.password_encrypted = ""
    elif form.password:
        proxy.password_encrypted = cipher.encrypt(form.password)
    db.commit()


def delete_proxy(db: Session, proxy: Proxy) -> None:
    used = usage_count(db, proxy.id)
    if used:
        raise ProxyActionError(
            f"Proxy {proxy.label} đang được {used} profile dùng. Gỡ khỏi profile trước khi xóa."
        )
    db.delete(proxy)
    db.commit()


def delete_many(db: Session, ids: list[int]) -> tuple[int, int]:
    """Delete the given proxies; ones still in use are skipped. Returns (deleted, skipped)."""
    deleted = skipped = 0
    for proxy in db.scalars(select(Proxy).where(Proxy.id.in_(ids))):
        if usage_count(db, proxy.id):
            skipped += 1
            continue
        db.delete(proxy)
        deleted += 1
    db.commit()
    return deleted, skipped


def apply_check_result(db: Session, proxy: Proxy, result: CheckResult) -> None:
    _apply(proxy, result)
    db.commit()


def _masked(ip: str) -> str:
    """'203.0.113.7' -> '203.0.x.x': enough to tell two exit IPs apart in a log."""
    parts = ip.split(".")
    return ".".join([*parts[:2], "x", "x"]) if len(parts) == 4 else ip.split(":")[0] + ":…"


def _apply(proxy: Proxy, result: CheckResult) -> None:
    proxy.last_checked_at = clock.now()
    if result.ok:
        if proxy.exit_ip and result.exit_ip and result.exit_ip != proxy.exit_ip:
            # antidetect-audit F2: the proxies are static, so a moving exit IP is worth knowing
            logger.warning(
                "Proxy %s exit IP changed: %s -> %s",
                proxy.id,
                _masked(proxy.exit_ip),
                _masked(result.exit_ip),
            )
        proxy.status = "ok"
        proxy.exit_ip, proxy.country_code = result.exit_ip, result.country_code
        proxy.latency_ms, proxy.last_error = result.latency_ms, None
    else:
        proxy.status, proxy.last_error = "error", result.error


# ---------- import ----------


def import_proxies(db: Session, cipher: Cipher, text: str, default_scheme: str) -> ImportResult:
    """Parse `text` and add it; `default_scheme` must be a real type (the route resolves "auto")."""
    return import_parsed(db, cipher, parse_many(text, default_scheme))  # raises over the line limit


async def import_and_check(state: Any, parsed: ParseResult) -> ImportResult:
    """Add the pasted proxies; an "auto" line gets the first type that works and keeps that check.

    `state` is the app state (settings, geoip, sessionmaker, cipher). An "auto" line where no type
    works becomes an error line: a proxy cannot be stored without its type. Lines naming their type
    are stored unchecked. At most `proxy_check_concurrency` proxies are checked at once.
    """
    checks = await _detect_auto(state, parsed)

    def save() -> ImportResult:
        with state.sessionmaker() as db:
            return import_parsed(db, state.cipher, parsed, checks)

    return await run_in_threadpool(save)


async def _detect_auto(state: Any, parsed: ParseResult) -> dict[int, CheckResult]:
    """Give each "auto" line the type that works, each proxy once; returns each line's check.

    Lines where no type works move to `parsed.errors`, named by host:port only.
    """
    settings = state.settings
    gate = asyncio.Semaphore(settings.proxy_check_concurrency)
    done: dict[tuple[str, int, str, str], tuple[str | None, CheckResult]] = {}

    def key_of(item: ParsedProxy) -> tuple[str, int, str, str]:
        return (item.host, item.port, item.username, item.password)

    async def one(key: tuple[str, int, str, str]) -> None:
        async with gate:
            done[key] = await detect_scheme(
                *key,
                url=settings.proxy_check_url,
                timeout=settings.proxy_check_timeout,
                geoip=state.geoip,
            )

    wanted = {key_of(item) for _number, item in parsed.items if item.scheme == AUTO}
    await asyncio.gather(*(one(key) for key in wanted))
    checks: dict[int, CheckResult] = {}
    kept: list[tuple[int, ParsedProxy]] = []
    for number, item in parsed.items:
        if item.scheme != AUTO:
            kept.append((number, item))
            continue
        scheme, result = done[key_of(item)]
        if scheme is None:
            parsed.errors.append((number, f"{item.host}:{item.port}", result.error or NOT_DETECTED))
            continue
        kept.append((number, replace(item, scheme=scheme)))
        checks[number] = result
    parsed.items = kept
    parsed.errors.sort()
    return checks


def import_parsed(
    db: Session,
    cipher: Cipher,
    parsed: ParseResult,
    checks: Mapping[int, CheckResult] | None = None,
) -> ImportResult:
    """Add every readable line; duplicates (stored or repeated in the paste) are only counted.

    `checks` holds, by line number, a check already made for a line; it is stored on the proxy
    that line adds or names.
    """
    checks = checks or {}
    result = ImportResult(errors=parsed.errors)
    named: set[tuple[str, str, int, str]] = set()
    for number, item in parsed.items:
        key = (item.scheme, item.host, item.port, item.username)
        if key in named:
            result.duplicates += 1
            continue
        found = find_existing(db, item.host, item.port, item.username, item.scheme)
        if found is not None:
            result.duplicates += 1
            proxy = found
        else:
            proxy = _from_parsed(item, cipher)
            db.add(proxy)
            db.flush()
            result.added += 1
        if (check := checks.get(number)) is not None:
            _apply(proxy, check)
        named.add(key)
    db.commit()
    return result


def _from_parsed(item: ParsedProxy, cipher: Cipher) -> Proxy:
    return Proxy(
        scheme=item.scheme,
        host=item.host,
        port=item.port,
        username=item.username,
        password_encrypted=cipher.encrypt(item.password) if item.password else "",
    )


# ---------- listing ----------


@dataclass(frozen=True, slots=True)
class ProxyFilter:
    q: str = ""
    status: str = ""
    scheme: str = ""
    country: str = ""

    def params(self) -> dict[str, str]:
        return {"q": self.q, "status": self.status, "scheme": self.scheme, "country": self.country}


def _filtered(filters: ProxyFilter) -> Select[tuple[Proxy]]:
    stmt = select(Proxy)
    if key := search_key(filters.q.strip()):
        stmt = stmt.where(
            or_(
                func.sc_search_key(Proxy.name).contains(key, autoescape=True),
                func.sc_search_key(Proxy.host).contains(key, autoescape=True),
                func.sc_search_key(func.coalesce(Proxy.exit_ip, "")).contains(key, autoescape=True),
            )
        )
    if filters.status in STATUSES:
        stmt = stmt.where(Proxy.status == filters.status)
    if filters.scheme in SCHEMES:
        stmt = stmt.where(Proxy.scheme == filters.scheme)
    if filters.country:
        stmt = stmt.where(Proxy.country_code == filters.country.upper())
    return stmt


def list_proxies(db: Session, filters: ProxyFilter, page: int = 1) -> Page:
    return paginate(db, _filtered(filters).order_by(Proxy.id.desc()), page)


def filtered_ids(db: Session, filters: ProxyFilter) -> list[int]:
    return list(db.scalars(_filtered(filters).with_only_columns(Proxy.id).order_by(Proxy.id)))


def country_codes(db: Session) -> list[str]:
    stmt = select(Proxy.country_code).where(Proxy.country_code.is_not(None)).distinct()
    return sorted(code for code in db.scalars(stmt) if code)


def alive_proxies(db: Session) -> list[Proxy]:
    """The proxies that passed their last check, oldest first (profiles picks among them, D34)."""
    return list(db.scalars(select(Proxy).where(Proxy.status == "ok").order_by(Proxy.id)))


def find_existing(
    db: Session, host: str, port: int, username: str, scheme: str | None = None
) -> Proxy | None:
    """The stored proxy with this endpoint and login (any type when `scheme` is None)."""
    stmt = select(Proxy).where(Proxy.host == host, Proxy.port == port, Proxy.username == username)
    if scheme is not None:
        stmt = stmt.where(Proxy.scheme == scheme)
    return db.scalars(stmt.order_by(Proxy.id)).first()


def add_parsed(db: Session, cipher: Cipher, item: ParsedProxy) -> Proxy:
    """Store one pasted proxy (a real type, not "auto"); the same one stored meanwhile is reused."""
    found = find_existing(db, item.host, item.port, item.username, item.scheme)
    if found is not None:
        return found
    proxy = _from_parsed(item, cipher)
    db.add(proxy)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        found = find_existing(db, item.host, item.port, item.username, item.scheme)
        if found is None:
            raise
        return found
    return proxy


def endpoint_url_of(item: ParsedProxy) -> str:
    """The checker URL of a pasted proxy not stored yet (credentials percent-encoded)."""
    return endpoint_url(item.scheme, item.host, item.port, item.username, item.password)
