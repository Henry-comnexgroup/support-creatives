"""/gmail: the list (gmail.view); add, edit, import, delete (gmail.manage); secrets (reveal)."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.gmail_accounts.models import STATUS_LABELS, STATUSES, GmailAccount
from app.modules.gmail_accounts.parsing import AccountLineError
from app.modules.gmail_accounts.permissions import GMAIL_MANAGE, GMAIL_REVEAL, GMAIL_VIEW
from app.modules.gmail_accounts.service import (
    AccountExtension,
    GmailActionError,
    GmailFilter,
    GmailForm,
    GmailFormError,
    create_account,
    current_code,
    delete_account,
    delete_many,
    extensions,
    get_account,
    import_accounts,
    list_accounts,
    reveal,
    set_status_many,
    update_account,
)
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.pagination import parse_page
from app.web.render import render
from app.web.toast import hx_toast

router = APIRouter(prefix="/gmail", include_in_schema=False)
CanView = Annotated[User, Depends(require(GMAIL_VIEW))]
CanManage = Annotated[User, Depends(require(GMAIL_MANAGE))]
CanReveal = Annotated[User, Depends(require(GMAIL_REVEAL))]
TABLE_TARGET = "gmail-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"gmailChanged": True}
STATUS_OPTIONS = [("", "Tất cả"), *((s, STATUS_LABELS[s]) for s in STATUSES)]
TOTP_OPTIONS = [("", "Tất cả"), ("yes", "Có 2FA"), ("no", "Chưa có 2FA")]
HELD_OPTIONS = [("", "Tất cả"), ("has", "Có"), ("none", "Chưa có")]
HELD_VALUES = ("has", "none")


def _permissions(request: Request) -> frozenset[str]:
    return getattr(request.state, "permissions", frozenset())


def _ext_filters(
    db: Session, query: Mapping[str, str], permissions: frozenset[str]
) -> tuple[frozenset[int] | None, frozenset[int], tuple[tuple[str, str], ...], list[Any]]:
    """Read every extension filter the caller may use: (include, exclude, values, shown)."""
    include: frozenset[int] | None = None
    exclude: frozenset[int] = frozenset()
    values: list[tuple[str, str]] = []
    shown: list[tuple[AccountExtension, str]] = []
    for ext in extensions():
        if not ext.filter_param or ext.held_ids is None:
            continue
        if ext.view_permission not in permissions:
            continue
        value = query.get(ext.filter_param, "")
        value = value if value in HELD_VALUES else ""
        shown.append((ext, value))
        if not value:
            continue
        values.append((ext.filter_param, value))
        held = ext.held_ids(db)
        if value == "has":
            include = held if include is None else include & held
        else:
            exclude = exclude | held
    return include, exclude, tuple(values), shown


def list_context(
    db: Session,
    filters: GmailFilter,
    page: int,
    permissions: frozenset[str],
    query: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    include, exclude, values, shown = _ext_filters(db, query or {}, permissions)
    filters = replace(
        filters, include_ids=include, exclude_ids=filters.exclude_ids | exclude, extra=values
    )
    found = list_accounts(db, filters, page)
    ids = [account.id for account in found.items]
    columns = [
        (ext, ext.rows(db, ids) if ext.rows is not None and ids else {})
        for ext in extensions()
        if ext.cell_template and ext.view_permission in permissions
    ]
    return {
        "page": found,
        "params": filters.params(),
        "filters": filters,
        "status_options": STATUS_OPTIONS,
        "totp_options": TOTP_OPTIONS,
        "held_options": HELD_OPTIONS,
        "ext_filters": shown,
        "ext_columns": columns,
        "ext_bulk": [
            ext
            for ext in extensions()
            if ext.bulk_template and ext.manage_permission in permissions
        ],
    }


@router.get("", response_class=HTMLResponse)
def gmail_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    status: str = "",
    totp: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(
        db,
        GmailFilter(q, status, totp),
        parse_page(page),
        _permissions(request),
        request.query_params,
    )
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "gmail/_table.html", **context)
    return render(request, "gmail/gmail.html", **context)


def _get(db: Session, account_id: int) -> GmailAccount:
    account = get_account(db, account_id)
    if account is None:
        raise HTTPException(status_code=404)
    return account


def _panel(
    request: Request,
    form: GmailForm,
    *,
    account: GmailAccount | None = None,
    errors: dict[str, str] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    return render(
        request,
        "gmail/_panel.html",
        status_code=status_code,
        form=form,
        account=account,
        errors=errors or {},
        status_options=STATUS_OPTIONS[1:],
    )


def _done(message: str, *, close_panel: bool = True) -> Response:
    extra = {**CHANGED, "sc:panel-close": True} if close_panel else CHANGED
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, extra=extra)


def _refused(message: str) -> Response:
    return hx_toast(Response(status_code=409), message, "error")


FormStr = Annotated[str, Form()]


def _form(
    email: str,
    password: str,
    recovery_email: str,
    recovery_phone: str,
    totp_secret: str,
    backup_codes: str,
    status: str,
    notes: str,
    clear_totp: str,
    clear_backup_codes: str,
) -> GmailForm:
    return GmailForm(
        email,
        password,
        recovery_email,
        recovery_phone,
        totp_secret,
        backup_codes,
        status,
        notes,
        bool(clear_totp),
        bool(clear_backup_codes),
    )


def _forget_secrets(form: GmailForm) -> None:
    """Never echo typed secrets back into a panel."""
    form.password = form.totp_secret = form.backup_codes = ""


@router.get("/new", response_class=HTMLResponse)
def new_panel(request: Request, _user: CanManage) -> HTMLResponse:
    return _panel(request, GmailForm())


@router.post("", response_class=HTMLResponse)
def create(
    request: Request,
    db: DbSession,
    _user: CanManage,
    email: FormStr = "",
    password: FormStr = "",
    recovery_email: FormStr = "",
    recovery_phone: FormStr = "",
    totp_secret: FormStr = "",
    backup_codes: FormStr = "",
    status: FormStr = "new",
    notes: FormStr = "",
    clear_totp: FormStr = "",
    clear_backup_codes: FormStr = "",
) -> Response:
    form = _form(
        email,
        password,
        recovery_email,
        recovery_phone,
        totp_secret,
        backup_codes,
        status,
        notes,
        clear_totp,
        clear_backup_codes,
    )
    try:
        account = create_account(db, request.app.state.cipher, form)
    except GmailFormError as error:
        _forget_secrets(form)
        return _panel(request, form, errors=error.errors, status_code=422)
    return _done(f"Đã thêm tài khoản {account.email}.")


@router.get("/{account_id:int}/edit", response_class=HTMLResponse)
def edit_panel(request: Request, db: DbSession, _user: CanManage, account_id: int) -> HTMLResponse:
    account = _get(db, account_id)
    return _panel(request, GmailForm.of(account), account=account)


@router.post("/{account_id:int}", response_class=HTMLResponse)
def update(
    request: Request,
    db: DbSession,
    _user: CanManage,
    account_id: int,
    email: FormStr = "",
    password: FormStr = "",
    recovery_email: FormStr = "",
    recovery_phone: FormStr = "",
    totp_secret: FormStr = "",
    backup_codes: FormStr = "",
    status: FormStr = "new",
    notes: FormStr = "",
    clear_totp: FormStr = "",
    clear_backup_codes: FormStr = "",
) -> Response:
    account = _get(db, account_id)
    form = _form(
        email,
        password,
        recovery_email,
        recovery_phone,
        totp_secret,
        backup_codes,
        status,
        notes,
        clear_totp,
        clear_backup_codes,
    )
    try:
        update_account(db, request.app.state.cipher, account, form)
    except GmailFormError as error:
        _forget_secrets(form)
        return _panel(request, form, account=account, errors=error.errors, status_code=422)
    return _done(f"Đã lưu tài khoản {account.email}.")


@router.post("/{account_id:int}/delete")
def delete(db: DbSession, _user: CanManage, account_id: int) -> Response:
    account = _get(db, account_id)
    email = account.email
    try:
        delete_account(db, account)
    except GmailActionError as error:
        return _refused(error.message)
    return _done(f"Đã xóa tài khoản {email}.", close_panel=False)


NO_STORE = {"Cache-Control": "no-store"}


@router.get("/{account_id:int}/login", response_class=HTMLResponse)
def login_panel(request: Request, db: DbSession, _user: CanReveal, account_id: int) -> HTMLResponse:
    """Everything needed to sign in: shown only to people with gmail.reveal, never cached."""
    account = _get(db, account_id)
    cipher = request.app.state.cipher
    return render(
        request,
        "gmail/_login.html",
        headers=NO_STORE,
        account=account,
        secrets=reveal(cipher, account),
        code=current_code(cipher, account),
    )


@router.get("/{account_id:int}/totp", response_class=HTMLResponse)
def totp_box(request: Request, db: DbSession, _user: CanReveal, account_id: int) -> HTMLResponse:
    """The current 2FA code; the box asks again when the 30-second period ends."""
    account = _get(db, account_id)
    code = current_code(request.app.state.cipher, account)
    if code is None:
        raise HTTPException(status_code=404)
    return render(request, "gmail/_totp.html", headers=NO_STORE, account=account, code=code)


# ---------- paste a list ----------


def _import_panel(
    request: Request, text: str, error: str | None, status_code: int = 200
) -> HTMLResponse:
    return render(
        request, "gmail/_import_panel.html", status_code=status_code, text=text, error=error
    )


@router.get("/import", response_class=HTMLResponse)
def import_panel(request: Request, _user: CanManage) -> HTMLResponse:
    return _import_panel(request, "", None)


@router.post("/import", response_class=HTMLResponse)
def import_submit(
    request: Request, db: DbSession, _user: CanManage, text: FormStr = ""
) -> Response:
    if not text.strip():
        return _import_panel(request, text, "Dán ít nhất một dòng email|mật khẩu.", 422)
    try:
        result = import_accounts(db, request.app.state.cipher, text)
    except AccountLineError as error:
        return _import_panel(request, text, str(error), 422)
    response = render(request, "gmail/_import_result.html", result=result)
    message = f"Đã thêm {result.added} tài khoản."
    return hx_toast(response, message, "success" if result.added else "info", extra=CHANGED)


# ---------- several rows at once ----------

IdList = Annotated[list[int] | None, Form()]


@router.post("/bulk-status")
def bulk_status(
    db: DbSession, _user: CanManage, ids: IdList = None, new_status: FormStr = ""
) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn tài khoản nào.", "error")
    try:
        changed = set_status_many(db, ids, new_status)
    except GmailActionError as error:
        return hx_toast(Response(status_code=422), error.message, "error")
    return _done(f"Đã đổi {changed} tài khoản sang {STATUS_LABELS[new_status]}.", close_panel=False)


@router.post("/bulk-delete")
def bulk_delete(db: DbSession, _user: CanManage, ids: IdList = None) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn tài khoản nào.", "error")
    deleted, skipped = delete_many(db, ids)
    message = f"Đã xóa {deleted} tài khoản."
    if skipped:
        message += f" Giữ lại {skipped} tài khoản đang gán cho profile."
    return _done(message, close_panel=False)
