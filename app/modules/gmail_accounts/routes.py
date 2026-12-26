"""/gmail: the list (gmail.view); add, edit, import, delete (gmail.manage); secrets (reveal)."""

import logging
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.db import DbSession
from app.modules.gmail_accounts.models import STATUS_LABELS, STATUSES, GmailAccount
from app.modules.gmail_accounts.parsing import AccountLineError, parse_many
from app.modules.gmail_accounts.permissions import GMAIL_MANAGE, GMAIL_REVEAL, GMAIL_VIEW
from app.modules.gmail_accounts.service import (
    IMPORT_STATUS,
    AccountExtension,
    CreatedAccount,
    DeletePlan,
    ExtContext,
    ExtFormError,
    ExtNote,
    GmailActionError,
    GmailFilter,
    GmailForm,
    GmailFormError,
    ImportResult,
    cookie_count,
    cookie_texts,
    create_account,
    current_code,
    delete_account,
    extensions,
    get_account,
    import_accounts,
    list_accounts,
    reveal,
    set_status_many,
    update_account,
    validate_new,
)
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.pagination import parse_page
from app.web.render import render
from app.web.toast import hx_toast

logger = logging.getLogger(__name__)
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
EXT_FAILED = ExtNote(
    "Chưa làm xong việc sau khi thêm tài khoản, xem log của máy chủ.", warning=True
)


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


def _bulk_delete_confirm(permissions: frozenset[str]) -> str:
    notes = [
        ext.bulk_delete_note
        for ext in extensions()
        if ext.bulk_delete_note and ext.manage_permission in permissions
    ]
    return " ".join(
        ["Xóa các tài khoản đã chọn?", *notes, "Tài khoản đang gán cho profile chung được giữ lại."]
        if notes
        else ["Xóa các tài khoản đã chọn? Tài khoản đang gán cho profile sẽ được giữ lại."]
    )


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
        "bulk_delete_confirm": _bulk_delete_confirm(permissions),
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
    permissions = _permissions(request)
    context = list_context(
        db, GmailFilter(q, status, totp), parse_page(page), permissions, request.query_params
    )
    # D38: the Cookie column shows a few characters and copies the whole cookie, for reveal only
    context["cookies"] = (
        cookie_texts(request.app.state.cipher, context["page"].items)
        if GMAIL_REVEAL in permissions
        else {}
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
    ext_values: Mapping[str, Any] | None = None,
    status_code: int = 200,
) -> HTMLResponse:
    """The add or edit panel; adding also shows the extensions' form parts (D34)."""
    permissions = _permissions(request)
    ext_forms = [
        ext
        for ext in extensions()
        if account is None and ext.form_template and ext.manage_permission in permissions
    ]
    return render(
        request,
        "gmail/_panel.html",
        status_code=status_code,
        form=form,
        account=account,
        errors=errors or {},
        ext_forms=ext_forms,
        ext_values=ext_values if ext_values is not None else {},
        ext_errors=errors or {},
        status_options=STATUS_OPTIONS[1:],
        cookie_count=cookie_count(request.app.state.cipher, account) if account else 0,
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
    extra_code: str = "",
    cookie: str = "",
    clear_extra_code: str = "",
    clear_cookie: str = "",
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
        extra_code,
        cookie,
        bool(clear_extra_code),
        bool(clear_cookie),
    )


def _forget_secrets(form: GmailForm) -> None:
    """Never echo typed secrets back into a panel."""
    form.password = form.totp_secret = form.backup_codes = form.extra_code = form.cookie = ""


@router.get("/new", response_class=HTMLResponse)
def new_panel(request: Request, _user: CanManage) -> HTMLResponse:
    return _panel(request, GmailForm())


# fields of the add form that are never sent back into the panel
SECRET_FIELDS = frozenset({"password", "totp_secret", "backup_codes", "extra_code", "cookie"})


def _notes_message(email: str, notes: list[ExtNote]) -> tuple[str, str]:
    """'Đã thêm tài khoản a@… · profile “a@…” · proxy US 1.2.3.4.' then the warnings."""
    plain = "".join(f" · {note.text}" for note in notes if not note.warning)
    warnings = "".join(f" {note.text}" for note in notes if note.warning)
    tone = "info" if warnings else "success"
    return f"Đã thêm tài khoản {email}{plain}.{warnings}", tone


@router.post("", response_class=HTMLResponse)
async def create(
    request: Request,
    user: CanManage,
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
    extra_code: FormStr = "",
    cookie: FormStr = "",
) -> Response:
    """Check everything (the account, then each extension's part), save, then let them act.

    Nothing is saved while any part is wrong; an extension failing after the save keeps the
    account and says so in the toast.
    """
    state = request.app.state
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
        extra_code,
        cookie,
    )
    raw = await request.form()
    values = {key: value for key, value in raw.items() if key not in SECRET_FIELDS}
    ctx = ExtContext(state=state, actor=user, permissions=_permissions(request))
    active = [ext for ext in extensions() if ext.manage_permission in ctx.permissions]

    def check_account() -> dict[str, str]:
        with state.sessionmaker() as db:
            try:
                validate_new(db, state.cipher, form)
            except GmailFormError as error:
                return error.errors
            return {}

    errors = await run_in_threadpool(check_account)
    prepared: dict[int, Any] = {}
    for index, ext in enumerate(active):
        if ext.prepare is None:
            continue
        try:
            prepared[index] = await ext.prepare(ctx, values)
        except ExtFormError as error:
            errors = {**error.errors, **errors}
    if errors:
        _forget_secrets(form)
        return _panel(request, form, errors=errors, ext_values=values, status_code=422)

    def save() -> CreatedAccount | dict[str, str]:
        with state.sessionmaker() as db:
            try:
                account = create_account(db, state.cipher, form)
            except GmailFormError as error:  # someone added the same email meanwhile
                return error.errors
            return CreatedAccount(account.id, account.email)

    saved = await run_in_threadpool(save)
    if isinstance(saved, dict):
        _forget_secrets(form)
        return _panel(request, form, errors=saved, ext_values=values, status_code=422)
    notes_found: list[ExtNote] = []
    for index, ext in enumerate(active):
        if ext.after_create is None:
            continue
        try:
            notes_found.extend(await ext.after_create(ctx, saved, prepared.get(index)))
        except Exception:  # the account is saved; say the rest did not finish
            logger.exception("An extension failed after adding Gmail %s", saved.id)
            notes_found.append(EXT_FAILED)
    message, tone = _notes_message(saved.email, notes_found)
    extra = {**CHANGED, "sc:panel-close": True}
    return hx_toast(Response(headers={"HX-Reswap": "none"}), message, tone, extra=extra)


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
    extra_code: FormStr = "",
    cookie: FormStr = "",
    clear_extra_code: FormStr = "",
    clear_cookie: FormStr = "",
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
        extra_code,
        cookie,
        clear_extra_code,
        clear_cookie,
    )
    try:
        update_account(db, request.app.state.cipher, account, form)
    except GmailFormError as error:
        _forget_secrets(form)
        return _panel(request, form, account=account, errors=error.errors, status_code=422)
    return _done(f"Đã lưu tài khoản {account.email}.")


def _delete_plans(
    request: Request, db: Session, user: User, account: GmailAccount
) -> list[DeletePlan]:
    """Each extension's say (holders of its manage permission only)."""
    ctx = ExtContext(state=request.app.state, actor=user, permissions=_permissions(request))
    return [
        ext.before_delete(ctx, db, account)
        for ext in extensions()
        if ext.before_delete is not None and ext.manage_permission in ctx.permissions
    ]


def _delete_one(
    request: Request, db: Session, user: User, account: GmailAccount
) -> list[DeletePlan]:
    """Delete the account and what the extensions also remove; the plans that ran.

    Raises GmailActionError when an extension refuses or the account is still in use.
    """
    plans = _delete_plans(request, db, user, account)
    if refused := next((plan for plan in plans if plan.kind == "refuse"), None):
        raise GmailActionError(refused.reason)
    also = [plan for plan in plans if plan.kind == "also" and plan.run is not None]
    for plan in also:
        plan.run(db)  # type: ignore[misc]
    delete_account(db, account)
    return also


@router.post("/{account_id:int}/delete")
def delete(request: Request, db: DbSession, user: CanManage, account_id: int) -> Response:
    account = _get(db, account_id)
    email = account.email
    try:
        also = _delete_one(request, db, user, account)
    except GmailActionError as error:
        return _refused(error.message)
    extra = "".join(f" và {plan.label}" for plan in also)
    return _done(f"Đã xóa tài khoản {email}{extra}.", close_panel=False)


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
    request: Request,
    text: str,
    error: str | None,
    status_code: int = 200,
    ext_values: Mapping[str, Any] | None = None,
    status: str = IMPORT_STATUS,
    ext_errors: Mapping[str, str] | None = None,
) -> HTMLResponse:
    permissions = _permissions(request)
    active = [ext for ext in extensions() if ext.manage_permission in permissions]
    return render(
        request,
        "gmail/_import_panel.html",
        status_code=status_code,
        text=text,
        error=error,
        status=status,
        status_options=STATUS_OPTIONS[1:],
        ext_inputs=[ext for ext in active if ext.import_input_template],
        ext_errors=ext_errors if ext_errors is not None else {},
        ext_imports=[ext for ext in active if ext.import_template],
        ext_values=ext_values if ext_values is not None else {},
    )


@router.get("/import", response_class=HTMLResponse)
def import_panel(request: Request, _user: CanManage) -> HTMLResponse:
    return _import_panel(request, "", None)


EMPTY_PASTE = "Dán ít nhất một dòng email|mật khẩu."
EMPTY_BOXES = "Dán ít nhất một dòng proxy hoặc Gmail."  # D35: an extension's box counts too


@router.post("/import", response_class=HTMLResponse)
async def import_submit(
    request: Request, user: CanManage, text: FormStr = "", status: FormStr = IMPORT_STATUS
) -> Response:
    """Add the pasted accounts with the chosen status, then let each extension act on the new ones.

    In order (D35): the Gmail box and the status are checked; each extension reads its own box
    (`prepare_import`, before any account is saved: profiles stores and checks the pasted proxies
    there); the accounts are saved; `after_import` (D34) gets the new ones.
    """
    state = request.app.state
    raw = await request.form()
    values = {key: value for key, value in raw.items() if key != "text"}
    ctx = ExtContext(state=state, actor=user, permissions=_permissions(request))
    active = [ext for ext in extensions() if ext.manage_permission in ctx.permissions]

    def refuse(message: str | None, ext_errors: Mapping[str, str] | None = None) -> HTMLResponse:
        return _import_panel(request, text, message, 422, values, status, ext_errors)

    if status not in STATUSES:
        return refuse("Trạng thái không hợp lệ.")
    if text.strip():
        try:
            parse_many(text)  # only the line limit can refuse the whole paste
        except AccountLineError as error:
            return refuse(str(error))
    else:
        fields = [name for ext in active for name in ext.import_input_fields]
        if not any(str(values.get(name, "")).strip() for name in fields):
            return refuse(EMPTY_BOXES if fields else EMPTY_PASTE)

    prepared: dict[int, Any] = {}
    ext_errors: dict[str, str] = {}
    for index, ext in enumerate(active):
        if ext.prepare_import is None:
            continue
        try:
            value = await ext.prepare_import(ctx, values)
        except ExtFormError as error:
            ext_errors |= error.errors
            continue
        if value is not None:
            prepared[index] = value
    if ext_errors:
        return refuse(None, ext_errors)

    def run() -> ImportResult:
        result = ImportResult()
        if text.strip():
            with state.sessionmaker() as db:
                result = import_accounts(db, state.cipher, text, status)
        if result.added_ids:
            for index, ext in enumerate(active):
                if ext.after_import is None:
                    continue
                ext_ctx = replace(ctx, prepared=prepared.get(index))
                try:
                    result.notes.extend(ext.after_import(ext_ctx, result.added_ids, values))
                except Exception:  # the accounts are saved; say the rest did not finish
                    logger.exception("An extension failed after importing Gmail accounts")
                    result.notes.append(EXT_FAILED.text)
        result.sections = [
            (ext.import_result_template, prepared[index])
            for index, ext in enumerate(active)
            if index in prepared and ext.import_result_template
        ]
        return result

    found = await run_in_threadpool(run)
    response = render(request, "gmail/_import_result.html", result=found)
    if text.strip():
        message = f"Đã thêm {found.added} tài khoản."
        if found.updated:  # D38
            message += f" Cập nhật mã/cookie cho {found.updated} tài khoản."
        tone = "success" if found.added or found.updated else "info"
    else:
        message, tone = "Đã nhập xong.", "success"
    return hx_toast(response, message, tone, extra=CHANGED)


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
def bulk_delete(request: Request, db: DbSession, user: CanManage, ids: IdList = None) -> Response:
    if not ids:
        return hx_toast(Response(status_code=422), "Chưa chọn tài khoản nào.", "error")
    deleted = skipped = 0
    extras: Counter[str] = Counter()
    for account_id in dict.fromkeys(ids):
        account = get_account(db, account_id)
        if account is None:
            continue
        try:
            also = _delete_one(request, db, user, account)
        except GmailActionError:
            db.rollback()
            skipped += 1
            continue
        deleted += 1
        extras.update(plan.noun for plan in also)
    message = f"Đã xóa {deleted} tài khoản"
    if extras:
        message += ", kèm " + ", ".join(f"{count} {noun}" for noun, count in extras.items())
    message += "."
    if skipped:
        message += f" Giữ lại {skipped} tài khoản đang gán cho profile."
    return _done(message, close_panel=False)
