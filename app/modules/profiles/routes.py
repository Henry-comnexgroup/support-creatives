"""/profiles: the list (profiles.view); add, edit, clone, delete, regenerate (profiles.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.gmail_accounts import service as gmail_service
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.modules.profiles import fingerprint, service
from app.modules.profiles.models import OS_LABELS, OSES, Profile
from app.modules.profiles.permissions import PROFILES_MANAGE, PROFILES_VIEW
from app.modules.profiles.service import (
    ProfileActionError,
    ProfileFilter,
    ProfileForm,
    ProfileFormError,
)
from app.modules.proxies import service as proxy_service
from app.modules.proxies.models import Proxy
from app.pagination import parse_page
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/profiles", include_in_schema=False)
CanView = Annotated[User, Depends(require(PROFILES_VIEW))]
CanManage = Annotated[User, Depends(require(PROFILES_MANAGE))]
TABLE_TARGET = "profiles-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"profilesChanged": True}
OS_OPTIONS = [("", "Tất cả"), *((key, OS_LABELS[key]) for key in OSES)]
PROXY_OPTIONS = [
    ("", "Tất cả"),
    ("has", "Có proxy"),
    ("none", "Chưa có proxy"),
    ("error", "Proxy lỗi"),
]


def list_context(db: Session, filters: ProfileFilter, page_number: int) -> dict[str, Any]:
    return {
        "page": service.list_profiles(db, filters, page_number),
        "params": filters.params(),
        "filters": filters,
        "os_options": OS_OPTIONS,
        "proxy_options": PROXY_OPTIONS,
        "extensions": service.row_extensions(),
    }


@router.get("", response_class=HTMLResponse)
def profiles_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    os: str = "",
    proxy: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, ProfileFilter(q, os, proxy), parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "profiles/_table.html", **context)
    return render(request, "profiles/profiles.html", **context)


# ---------- add and edit ----------

OPTION_LIMIT = 20
PROXY_STATUS_TEXT = {"ok": "Hoạt động", "error": "Lỗi", "unchecked": "Chưa kiểm tra"}
FormStr = Annotated[str, Form()]
IdList = Annotated[list[int] | None, Form()]
IdListQuery = Annotated[list[int] | None, Query()]


def proxy_text(
    proxy: Proxy,
    gmail: int | None = None,
    cap: int | None = None,
    countries: frozenset[str] = frozenset(),
) -> str:
    """One line for a proxy in a picker: 'Hà Nội 1 · VN · Hoạt động', then '· 1/2 Gmail' when
    the Gmail it carries are given (antidetect-audit F2), then '· ngoài nước cho phép' when it is
    outside SC_PROXY_EXIT_COUNTRIES (D40: still yours to pick by hand, never picked on its own)."""
    parts = [proxy.label, proxy.country_code or "", PROXY_STATUS_TEXT[proxy.status]]
    if gmail is not None and cap is not None:
        parts.append(f"{gmail}/{cap} Gmail")
    if countries and (proxy.country_code or "").upper() not in countries:
        parts.append("ngoài nước cho phép")
    return " · ".join(part for part in parts if part)


def _generator(request: Request) -> fingerprint.Generator | None:
    """Tests put a fake on app.state so they do not run Camoucat for every profile."""
    return getattr(request.app.state, "fingerprint_generator", None)


def _get(db: Session, profile_id: int) -> Profile:
    profile = service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(status_code=404)
    return profile


def _proxy_id(raw: str) -> int | None:
    if not raw.strip():
        return None
    try:
        return int(raw)
    except ValueError:
        return -1  # never a real proxy: the service answers "no longer in the pool"


def _panel(
    request: Request,
    db: Session,
    form: ProfileForm,
    *,
    profile: Profile | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    proxy = proxy_service.get_proxy(db, form.proxy_id) if form.proxy_id is not None else None
    accounts = gmail_service.get_accounts(db, form.gmail_ids)
    return render(
        request,
        "profiles/_panel.html",
        status_code=status_code,
        form=form,
        profile=profile,
        errors=errors or {},
        chosen_proxy=proxy,
        chosen_proxy_text=proxy_text(proxy) if proxy else "",
        chosen_gmails=[accounts[i] for i in dict.fromkeys(form.gmail_ids) if i in accounts],
        fp=fingerprint.summarize(fingerprint.unpack(profile.fingerprint)) if profile else None,
        open_reason=service.blocked_reason(profile.id) if profile else None,
    )


def _done(message: str, tone: str = "success", *, close_panel: bool = True) -> Response:
    extra = {**CHANGED, "sc:panel-close": True} if close_panel else CHANGED
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, tone, extra=extra)


@router.get("/new", response_class=HTMLResponse)
def new_panel(request: Request, db: DbSession, _user: CanManage) -> HTMLResponse:
    return _panel(request, db, ProfileForm())


@router.post("", response_class=HTMLResponse)
def create(
    request: Request,
    db: DbSession,
    user: CanManage,
    name: FormStr = "",
    proxy_id: FormStr = "",
    gmail_ids: IdList = None,
    notes: FormStr = "",
) -> Response:
    form = ProfileForm(name, _proxy_id(proxy_id), gmail_ids or [], notes)
    try:
        profile = service.create_profile(
            db, request.app.state.settings, user, form, _generator(request)
        )
    except ProfileFormError as error:
        return _panel(request, db, form, errors=error.errors, status_code=422)
    return _done(f"Đã thêm profile {profile.name}.")


def _form_of(profile: Profile) -> ProfileForm:
    return ProfileForm(
        profile.name,
        profile.proxy_id,
        service.profile_gmail_ids(profile),
        profile.notes,
    )


@router.get("/{profile_id:int}/edit", response_class=HTMLResponse)
def edit_panel(request: Request, db: DbSession, _user: CanManage, profile_id: int) -> HTMLResponse:
    profile = _get(db, profile_id)
    return _panel(request, db, _form_of(profile), profile=profile)


@router.post("/{profile_id:int}", response_class=HTMLResponse)
def update(
    request: Request,
    db: DbSession,
    _user: CanManage,
    profile_id: int,
    name: FormStr = "",
    proxy_id: FormStr = "",
    gmail_ids: IdList = None,
    notes: FormStr = "",
) -> Response:
    profile = _get(db, profile_id)
    # the system is never changed here: only "Tạo lại fingerprint" does, and it is always Linux
    form = ProfileForm(name, _proxy_id(proxy_id), gmail_ids or [], notes)
    try:
        changed = service.update_profile(
            db, profile, form, max_gmail_per_proxy=request.app.state.settings.max_gmail_per_proxy
        )
    except ProfileFormError as error:
        return _panel(request, db, form, profile=profile, errors=error.errors, status_code=422)
    if not changed:
        return _done("Không có gì thay đổi.", "info")
    return _done(f"Đã lưu profile {profile.name}.")


# ---------- the pickers ----------


@router.get("/_proxy-options", response_class=HTMLResponse)
def proxy_options(request: Request, db: DbSession, _user: CanManage, q: str = "") -> HTMLResponse:
    filters = [proxy_service.ProxyFilter(q=q)]
    if len(q.strip()) == 2:  # "vn" also finds proxies by country code
        filters.append(proxy_service.ProxyFilter(country=q.strip()))
    found: dict[int, Proxy] = {}
    for proxy_filter in filters:
        for proxy in proxy_service.list_proxies(db, proxy_filter).items:
            found.setdefault(proxy.id, proxy)
    listed = list(found.values())[:OPTION_LIMIT]
    gmail = service.gmail_by_proxy(db, [proxy.id for proxy in listed])
    settings = request.app.state.settings
    cap, countries = settings.max_gmail_per_proxy, settings.exit_countries
    shown = [(proxy, proxy_text(proxy, gmail.get(proxy.id, 0), cap, countries)) for proxy in listed]
    return render(request, "profiles/_proxy_options.html", options=shown)


@router.get("/_gmail-options", response_class=HTMLResponse)
def gmail_options(
    request: Request,
    db: DbSession,
    _user: CanManage,
    q: str = "",
    profile: int | None = None,
    gmail_ids: IdListQuery = None,
) -> HTMLResponse:
    # not on offer: accounts of other profiles, and the ones already picked in this form
    hidden = service.taken_gmail_ids(db, profile) | frozenset(gmail_ids or [])
    page = gmail_service.list_accounts(db, gmail_service.GmailFilter(q=q, exclude_ids=hidden))
    return render(request, "profiles/_gmail_options.html", accounts=page.items[:OPTION_LIMIT])


# ---------- regenerate, clone, delete ----------


def _refused(message: str) -> Response:
    return hx_toast(Response(status_code=409), message, "error")


def _fingerprint_box(
    request: Request, profile: Profile, *, error: str = "", status_code: int = 200
) -> HTMLResponse:
    return render(
        request,
        "profiles/_fingerprint.html",
        status_code=status_code,
        profile=profile,
        fp=fingerprint.summarize(fingerprint.unpack(profile.fingerprint)),
        regen_error=error,
    )


@router.post("/{profile_id:int}/regenerate", response_class=HTMLResponse)
def regenerate(request: Request, db: DbSession, _user: CanManage, profile_id: int) -> Response:
    """Swap only the fingerprint block, so what was typed in the rest of the panel stays."""
    profile = _get(db, profile_id)
    try:
        service.regenerate_fingerprint(db, profile, _generator(request))
    except ProfileActionError as error:
        return _refused(error.message)
    return hx_toast(
        _fingerprint_box(request, profile),
        f"Đã tạo lại fingerprint của {profile.name}.",
        extra=CHANGED,
    )


@router.post("/{profile_id:int}/clone", response_class=HTMLResponse)
def clone(request: Request, db: DbSession, user: CanManage, profile_id: int) -> Response:
    original = _get(db, profile_id)
    try:
        copy = service.clone_profile(
            db, request.app.state.settings, user, original, _generator(request)
        )
    except ProfileFormError as error:
        return _refused(next(iter(error.errors.values())))
    # the answer is the copy's edit panel: the row asks for it with hx-target="#panel-body"
    return hx_toast(
        _panel(request, db, _form_of(copy), profile=copy),
        f"Đã nhân bản thành {copy.name}.",
        extra=CHANGED,
    )


@router.post("/{profile_id:int}/delete")
def delete(request: Request, db: DbSession, _user: CanManage, profile_id: int) -> Response:
    profile = _get(db, profile_id)
    name = profile.name
    try:
        warning = service.delete_profile(db, request.app.state.settings, profile)
    except ProfileActionError as error:
        return _refused(error.message)
    if warning:
        return _done(warning, "error", close_panel=False)
    return _done(f"Đã xóa profile {name}.", close_panel=False)


@router.post("/bulk-delete")
def bulk_delete(request: Request, db: DbSession, _user: CanManage, ids: IdList = None) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn profile nào.", "error")
    result = service.delete_many(db, request.app.state.settings, ids)
    message = (
        f"Đã xóa {result.deleted} profile." if result.deleted else "Không xóa được profile nào."
    )
    if result.skipped:
        message += f" Bỏ qua {result.skipped} profile đang mở trình duyệt."
    if result.warnings:
        message += (
            f" {result.warnings} profile đã xóa nhưng chưa xóa được thư mục dữ liệu;"
            " xóa thủ công trên máy chủ."
        )
    failed = result.deleted == 0 or result.warnings > 0
    return _done(message, "error" if failed else "success", close_panel=False)
