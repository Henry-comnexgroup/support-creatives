"""Proxies: create, edit, delete, import; Playwright settings and usage for other modules."""

import asyncio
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
from app.modules.proxies import checker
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

UsageCounter = Callable[[Session, int], int]
_usage_counters: list[UsageCounter] = []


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
    ids: list[int] = field(default_factory=list)  # every proxy the paste names, once, line order
    new_ids: list[int] = field(default_factory=list)  # the ones this paste added
    alive: int = 0  # of the proxies checked during the import (D35)
    dead: int = 0


# ---------- usage by other modules ----------


def register_usage_counter(counter: UsageCounter) -> Callable[[], None]:
    """profiles registers how many profiles use a proxy; returns a function that unregisters it."""
    _usage_counters.append(counter)
    return lambda: _usage_counters.remove(counter)


def usage_count(db: Session, proxy_id: int) -> int:
    return sum(counter(db, proxy_id) for counter in _usage_counters)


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


def _apply(proxy: Proxy, result: CheckResult) -> None:
    proxy.last_checked_at = clock.now()
    if result.ok:
        proxy.status = "ok"
        proxy.exit_ip, proxy.country_code = result.exit_ip, result.country_code
        proxy.latency_ms, proxy.last_error = result.latency_ms, None
    else:
        proxy.status, proxy.last_error = "error", result.error


# ---------- import ----------


def import_proxies(db: Session, cipher: Cipher, text: str, default_scheme: str) -> ImportResult:
    """Parse `text` and add it; `default_scheme` must be a real type (the route resolves "auto")."""
    return import_parsed(db, cipher, parse_many(text, default_scheme))  # raises over the line limit


async def import_and_check(
    state: Any, parsed: ParseResult, *, check_known_schemes: bool = False
) -> ImportResult:
    """Add the pasted proxies; an "auto" line gets the first type that works and keeps that check.

    `state` is the app state (settings, geoip, sessionmaker, cipher). An "auto" line where no type
    works becomes an error line: a proxy cannot be stored without its type. Lines naming their type
    are stored unchecked, unless `check_known_schemes` (D35, proxies pasted with Gmail accounts):
    then every line is checked, and a line naming a stored proxy (of any type when the line names
    none) checks that proxy again with its stored type and login. At most
    `proxy_check_concurrency` proxies are checked at once.
    """
    stored: dict[int, str] = {}
    if check_known_schemes:
        stored = await run_in_threadpool(_match_stored, state, parsed)
    checks = await _check_lines(state, parsed, stored, check_all=check_known_schemes)

    def save() -> ImportResult:
        with state.sessionmaker() as db:
            return import_parsed(db, state.cipher, parsed, checks)

    return await run_in_threadpool(save)


def _match_stored(state: Any, parsed: ParseResult) -> dict[int, str]:
    """Lines naming a stored proxy take its type; returns that proxy's checker URL by line."""
    urls: dict[int, str] = {}
    kept: list[tuple[int, ParsedProxy]] = []
    with state.sessionmaker() as db:
        for number, item in parsed.items:
            scheme = None if item.scheme == AUTO else item.scheme
            found = find_existing(db, item.host, item.port, item.username, scheme)
            if found is not None:
                item = replace(item, scheme=found.scheme)
                urls[number] = proxy_url(found, state.cipher)
            kept.append((number, item))
    parsed.items = kept
    return urls


async def _check_lines(
    state: Any, parsed: ParseResult, stored: Mapping[int, str], *, check_all: bool
) -> dict[int, CheckResult]:
    """Check the lines that need it, each proxy once; returns each line's check.

    "auto" lines get the type that works (lines where none does move to `parsed.errors`); with
    `check_all`, lines with a type are checked too, through `stored` URLs for stored proxies.
    """
    settings = state.settings
    gate = asyncio.Semaphore(settings.proxy_check_concurrency)
    done: dict[tuple[str, ...], tuple[str | None, CheckResult]] = {}

    def target(number: int, item: ParsedProxy) -> tuple[str, ...] | None:
        if number in stored:
            return ("url", stored[number])
        if item.scheme == AUTO:
            return ("auto", item.host, str(item.port), item.username, item.password)
        return ("url", endpoint_url_of(item)) if check_all else None

    async def one(key: tuple[str, ...]) -> None:
        async with gate:
            if key[0] == "auto":
                _kind, host, port, username, password = key
                done[key] = await detect_scheme(
                    host,
                    int(port),
                    username,
                    password,
                    url=settings.proxy_check_url,
                    timeout=settings.proxy_check_timeout,
                    geoip=state.geoip,
                )
            else:
                result = await checker.check(
                    key[1],
                    url=settings.proxy_check_url,
                    timeout=settings.proxy_check_timeout,
                    geoip=state.geoip,
                )
                done[key] = (None, result)

    targets = {number: target(number, item) for number, item in parsed.items}
    await asyncio.gather(*(one(key) for key in {k for k in targets.values() if k is not None}))
    checks: dict[int, CheckResult] = {}
    kept: list[tuple[int, ParsedProxy]] = []
    for number, item in parsed.items:
        key = targets[number]
        if key is None:
            kept.append((number, item))
            continue
        scheme, result = done[key]
        if item.scheme != AUTO:
            kept.append((number, item))
        elif scheme is None:
            parsed.errors.append((number, f"{item.host}:{item.port}", result.error or NOT_DETECTED))
            continue
        else:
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
    that line adds or names. `ids` lists every proxy the paste names, stored or new, once, in
    line order.
    """
    checks = checks or {}
    result = ImportResult(errors=parsed.errors)
    named: dict[tuple[str, str, int, str], int] = {}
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
            result.new_ids.append(proxy.id)
            result.added += 1
        if (check := checks.get(number)) is not None:
            _apply(proxy, check)
            if check.ok:
                result.alive += 1
            else:
                result.dead += 1
        named[key] = proxy.id
        result.ids.append(proxy.id)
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
