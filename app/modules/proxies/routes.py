"""/proxies: the list (proxies.view); create, edit, import, check, delete (proxies.manage)."""

import asyncio
from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.proxies.checker import (
    AUTO,
    DETECT_ORDER,
    NOT_DETECTED,
    UNREACHABLE,
    CheckResult,
    CheckRun,
    check,
    detect_scheme,
    run_checks,
)
from app.modules.proxies.models import SCHEMES, Proxy
from app.modules.proxies.parsing import (
    ParsedProxy,
    ParseResult,
    ProxyLineError,
    parse_many,
    valid_host,
)
from app.modules.proxies.permissions import PROXIES_MANAGE, PROXIES_VIEW
from app.modules.proxies.service import (
    ImportResult,
    ProxyActionError,
    ProxyFilter,
    ProxyForm,
    ProxyFormError,
    apply_check_result,
    country_codes,
    create_proxy,
    delete_many,
    delete_proxy,
    filtered_ids,
    get_proxy,
    import_parsed,
    list_proxies,
    proxy_url,
    reveal_password,
    update_proxy,
)
from app.pagination import parse_page
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/proxies", include_in_schema=False)
CanView = Annotated[User, Depends(require(PROXIES_VIEW))]
CanManage = Annotated[User, Depends(require(PROXIES_MANAGE))]
TABLE_TARGET = "proxies-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"proxiesChanged": True}
STATUS_OPTIONS = [
    ("", "Tất cả"),
    ("ok", "Hoạt động"),
    ("error", "Lỗi"),
    ("unchecked", "Chưa kiểm tra"),
]
SCHEME_OPTIONS = [("", "Tất cả"), *((s, s) for s in SCHEMES)]


def list_context(db: Session, filters: ProxyFilter, page: int) -> dict[str, Any]:
    return {
        "check_run": None,
        "page": list_proxies(db, filters, page),
        "params": filters.params(),
        "filters": filters,
        "status_options": STATUS_OPTIONS,
        "scheme_options": SCHEME_OPTIONS,
        "country_options": [("", "Tất cả"), *((c, c) for c in country_codes(db))],
    }


@router.get("", response_class=HTMLResponse)
def proxies_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    status: str = "",
    scheme: str = "",
    country: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, ProxyFilter(q, status, scheme, country), parse_page(page))
    run = getattr(request.app.state, "proxy_check_run", None)
    context["check_run"] = run if run is not None and not run.finished else None
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "proxies/_table.html", **context)
    return render(request, "proxies/proxies.html", **context)


def _get(db: Session, proxy_id: int) -> Proxy:
    proxy = get_proxy(db, proxy_id)
    if proxy is None:
        raise HTTPException(status_code=404)
    return proxy


def _panel(
    request: Request,
    form: ProxyForm,
    *,
    proxy: Proxy | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return render(
        request,
        "proxies/_panel.html",
        status_code=status_code,
        form=form,
        proxy=proxy,
        errors=errors or {},
        schemes=SCHEMES if proxy else (AUTO, *SCHEMES),  # "auto" only when adding
    )


def _done(message: str, *, close_panel: bool = True) -> Response:
    extra = {**CHANGED, "sc:panel-close": True} if close_panel else CHANGED
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, extra=extra)


def _refused(message: str) -> Response:
    return hx_toast(Response(status_code=409), message, "error")


FormStr = Annotated[str, Form()]


def _form(
    name: str, scheme: str, host: str, port: str, username: str, password: str, notes: str
) -> ProxyForm:
    return ProxyForm(name, scheme, host, port, username, password, notes)


@router.get("/new", response_class=HTMLResponse)
def new_panel(request: Request, _user: CanManage) -> HTMLResponse:
    return _panel(request, ProxyForm(scheme=AUTO))


@router.post("", response_class=HTMLResponse)
async def create(
    request: Request,
    _user: CanManage,
    name: FormStr = "",
    scheme: FormStr = AUTO,
    host: FormStr = "",
    port: FormStr = "",
    username: FormStr = "",
    password: FormStr = "",
    notes: FormStr = "",
) -> Response:
    state = request.app.state
    form = _form(name, scheme, host, port, username, password, notes)
    wanted_auto = form.scheme == AUTO
    found: CheckResult | None = None
    if wanted_auto:
        form.scheme = "http"  # placeholder: unusable host/port are reported by the form below
        host_value = form.host.strip().lower()
        port_value = int(form.port) if form.port.strip().isdigit() else 0
        if (
            valid_host(host_value)
            and 1 <= port_value <= 65535
            and bool(form.username.strip()) == bool(form.password)
        ):
            settings = state.settings
            detected, found = await detect_scheme(
                host_value,
                port_value,
                form.username.strip(),
                form.password,
                url=settings.proxy_check_url,
                timeout=settings.proxy_check_timeout,
                geoip=state.geoip,
            )
            if detected is None:
                form.scheme, form.password = AUTO, ""
                errors = {"scheme": found.error or NOT_DETECTED}
                return _panel(request, form, errors=errors, status_code=422)
            form.scheme = detected

    def save() -> str:
        with state.sessionmaker() as db:
            proxy = create_proxy(db, state.cipher, form)
            if found is not None:
                apply_check_result(db, proxy, found)
            return proxy.label

    try:
        label = await run_in_threadpool(save)
    except ProxyFormError as error:
        form.password = ""  # never echo a typed password back
        if wanted_auto:
            form.scheme = AUTO
        return _panel(request, form, errors=error.errors, status_code=422)
    suffix = f" (loại {form.scheme})" if wanted_auto else ""
    return _done(f"Đã thêm proxy {label}{suffix}.")


def _import_panel(
    request: Request, text: str, default_scheme: str, error: str | None, status_code: int = 200
) -> HTMLResponse:
    return render(
        request,
        "proxies/_import_panel.html",
        status_code=status_code,
        text=text,
        default_scheme=default_scheme,
        error=error,
        schemes=(AUTO, *SCHEMES),
    )


@router.get("/import", response_class=HTMLResponse)
def import_panel(request: Request, _user: CanManage) -> HTMLResponse:
    return _import_panel(request, "", AUTO, None)


async def _resolve_auto(state: Any, parsed: ParseResult) -> None:
    """Replace every "auto" type by the one that works; lines where none does become errors."""
    pending = {
        (item.host, item.port, item.username, item.password)
        for _number, item in parsed.items
        if item.scheme == AUTO
    }
    if not pending:
        return
    settings = state.settings
    gate = asyncio.Semaphore(settings.proxy_check_concurrency)
    found: dict[tuple[str, int, str, str], tuple[str | None, str]] = {}

    async def one(key: tuple[str, int, str, str]) -> None:
        async with gate:
            scheme, result = await detect_scheme(
                *key,
                url=settings.proxy_check_url,
                timeout=settings.proxy_check_timeout,
                geoip=state.geoip,
            )
        found[key] = (scheme, result.error or NOT_DETECTED)

    await asyncio.gather(*(one(key) for key in pending))
    kept: list[tuple[int, ParsedProxy]] = []
    for number, item in parsed.items:
        if item.scheme != AUTO:
            kept.append((number, item))
            continue
        scheme, reason = found[(item.host, item.port, item.username, item.password)]
        if scheme is None:
            parsed.errors.append((number, f"{item.host}:{item.port}", reason))
        else:
            kept.append((number, replace(item, scheme=scheme)))
    parsed.items = kept
    parsed.errors.sort()


@router.post("/import", response_class=HTMLResponse)
async def import_submit(
    request: Request,
    _user: CanManage,
    text: FormStr = "",
    default_scheme: FormStr = AUTO,
) -> Response:
    state = request.app.state
    if default_scheme not in (AUTO, *SCHEMES):
        default_scheme = AUTO
    if not text.strip():
        return _import_panel(request, text, default_scheme, "Dán ít nhất một dòng proxy.", 422)
    try:
        parsed = parse_many(text, default_scheme)
    except ProxyLineError as error:
        return _import_panel(request, text, default_scheme, str(error), 422)
    await _resolve_auto(state, parsed)

    def save() -> ImportResult:
        with state.sessionmaker() as db:
            return import_parsed(db, state.cipher, parsed)

    result = await run_in_threadpool(save)
    response = render(request, "proxies/_import_result.html", result=result)
    message = f"Đã thêm {result.added} proxy."
    return hx_toast(response, message, "success" if result.added else "info", extra=CHANGED)


@router.get("/{proxy_id:int}/edit", response_class=HTMLResponse)
def edit_panel(request: Request, db: DbSession, _user: CanManage, proxy_id: int) -> HTMLResponse:
    proxy = _get(db, proxy_id)
    return _panel(request, ProxyForm.of(proxy), proxy=proxy)


@router.post("/{proxy_id:int}", response_class=HTMLResponse)
def update(
    request: Request,
    db: DbSession,
    _user: CanManage,
    proxy_id: int,
    name: FormStr = "",
    scheme: FormStr = "http",
    host: FormStr = "",
    port: FormStr = "",
    username: FormStr = "",
    password: FormStr = "",
    notes: FormStr = "",
) -> Response:
    proxy = _get(db, proxy_id)
    form = _form(name, scheme, host, port, username, password, notes)
    try:
        update_proxy(db, request.app.state.cipher, proxy, form)
    except ProxyFormError as error:
        form.password = ""
        return _panel(request, form, proxy=proxy, errors=error.errors, status_code=422)
    return _done(f"Đã lưu proxy {proxy.label}.")


@router.get("/{proxy_id:int}/password", response_class=HTMLResponse)
def show_password(request: Request, db: DbSession, _user: CanManage, proxy_id: int) -> HTMLResponse:
    proxy = _get(db, proxy_id)
    return render(
        request,
        "proxies/_password.html",
        headers={"Cache-Control": "no-store"},
        password=reveal_password(request.app.state.cipher, proxy),
    )


@router.post("/{proxy_id:int}/delete")
def delete(db: DbSession, _user: CanManage, proxy_id: int) -> Response:
    proxy = _get(db, proxy_id)
    label = proxy.label
    try:
        delete_proxy(db, proxy)
    except ProxyActionError as error:
        return _refused(error.message)
    return _done(f"Đã xóa proxy {label}.", close_panel=False)


IdList = Annotated[list[int] | None, Form()]


@router.post("/bulk-delete")
def bulk_delete(db: DbSession, _user: CanManage, ids: IdList = None) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn proxy nào.", "error")
    deleted, skipped = delete_many(db, ids)
    message = f"Đã xóa {deleted} proxy."
    if skipped:
        message += f" Bỏ qua {skipped} proxy đang được profile dùng."
    return _done(message, close_panel=False)


@router.post("/{proxy_id:int}/check", response_class=HTMLResponse)
async def check_one(request: Request, _user: CanManage, proxy_id: int) -> Response:
    """Check now (up to SC_PROXY_CHECK_TIMEOUT seconds) and answer with the refreshed row."""
    state = request.app.state

    def load() -> tuple[str, str, str, int, str, str] | None:
        with state.sessionmaker() as db:
            proxy = get_proxy(db, proxy_id)
            if proxy is None:
                return None
            return (
                proxy_url(proxy, state.cipher),
                proxy.scheme,
                proxy.host,
                proxy.port,
                proxy.username,
                reveal_password(state.cipher, proxy),
            )

    loaded = await run_in_threadpool(load)
    if loaded is None:
        raise HTTPException(status_code=404)
    url, scheme, host, port, username, password = loaded
    settings = state.settings
    result = await check(
        url, url=settings.proxy_check_url, timeout=settings.proxy_check_timeout, geoip=state.geoip
    )
    hint = ""
    if not result.ok and result.error == UNREACHABLE:
        # Most "cannot connect" cases are a wrong type: say which one works.
        others = tuple(s for s in DETECT_ORDER if s != scheme)
        better, _ = await detect_scheme(
            host,
            port,
            username,
            password,
            url=settings.proxy_check_url,
            timeout=settings.proxy_check_timeout,
            geoip=state.geoip,
            schemes=others,
        )
        if better is not None:
            hint = f" Proxy này chạy được với loại {better}: hãy sửa Loại {scheme} thành {better}."

    def save() -> Proxy:
        with state.sessionmaker() as db:
            proxy = _get(db, proxy_id)
            apply_check_result(db, proxy, result)
            return proxy

    proxy = await run_in_threadpool(save)
    response = render(request, "proxies/_row.html", p=proxy)
    if result.ok:
        message = f"{proxy.label} hoạt động: IP {result.exit_ip}, {result.latency_ms} ms."
        return hx_toast(response, message)
    return hx_toast(response, f"{proxy.label} lỗi: {result.error}{hint}", "error")


# ---------- check many, in the background ----------

BUSY = "Đang có lượt kiểm tra, đợi lượt đó xong rồi chạy lại."


def _save_result(state: Any, proxy_id: int, result: CheckResult) -> None:
    with state.sessionmaker() as db:
        proxy = get_proxy(db, proxy_id)
        if proxy is not None:  # deleted meanwhile
            apply_check_result(db, proxy, result)


@router.post("/check", response_class=HTMLResponse)
async def check_many(
    request: Request,
    _user: CanManage,
    ids: IdList = None,
    all: FormStr = "",
    q: FormStr = "",
    status: FormStr = "",
    scheme: FormStr = "",
    country: FormStr = "",
) -> Response:
    state = request.app.state
    current: CheckRun | None = getattr(state, "proxy_check_run", None)
    if current is not None and not current.finished:
        return hx_toast(Response(status_code=409), BUSY, "error")

    def load() -> list[tuple[int, str]]:
        with state.sessionmaker() as db:
            wanted = filtered_ids(db, ProxyFilter(q, status, scheme, country)) if all else ids or []
            proxies = [get_proxy(db, proxy_id) for proxy_id in wanted]
            return [(p.id, proxy_url(p, state.cipher)) for p in proxies if p is not None]

    items = await run_in_threadpool(load)
    if not items:
        return hx_toast(Response(status_code=422), "Chưa chọn proxy nào.", "error")

    settings = state.settings
    run = CheckRun(total=len(items))
    state.proxy_check_run = run

    async def check_one(url: str) -> CheckResult:
        return await check(
            url,
            url=settings.proxy_check_url,
            timeout=settings.proxy_check_timeout,
            geoip=state.geoip,
        )

    async def save(proxy_id: int, result: CheckResult) -> None:
        await run_in_threadpool(_save_result, state, proxy_id, result)

    run.task = asyncio.create_task(
        run_checks(
            run, items, check_one=check_one, save=save, concurrency=settings.proxy_check_concurrency
        )
    )
    return render(request, "proxies/_progress.html", run=run)


@router.get("/check/status", response_class=HTMLResponse)
def check_status(request: Request, _user: CanView) -> Response:
    run: CheckRun | None = getattr(request.app.state, "proxy_check_run", None)
    if run is None:
        return HTMLResponse("")
    response = render(request, "proxies/_progress.html", run=run)
    if run.finished and not run.reported:
        run.reported = True
        message = f"Đã kiểm tra {run.total} proxy: {run.ok} hoạt động, {run.failed} lỗi."
        return hx_toast(response, message, "success" if not run.failed else "info", extra=CHANGED)
    return response
