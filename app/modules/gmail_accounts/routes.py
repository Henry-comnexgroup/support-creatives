"""/gmail: the list (gmail.view); add, edit, import, delete (gmail.manage); secrets (reveal)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.gmail_accounts.models import STATUS_LABELS, STATUSES, GmailAccount
from app.modules.gmail_accounts.permissions import GMAIL_MANAGE, GMAIL_REVEAL, GMAIL_VIEW
from app.modules.gmail_accounts.service import GmailFilter, get_account, list_accounts
from app.modules.identity.deps import require
from app.modules.identity.models import User
from app.pagination import parse_page
from app.web.render import render

router = APIRouter(prefix="/gmail", include_in_schema=False)
CanView = Annotated[User, Depends(require(GMAIL_VIEW))]
CanManage = Annotated[User, Depends(require(GMAIL_MANAGE))]
CanReveal = Annotated[User, Depends(require(GMAIL_REVEAL))]
TABLE_TARGET = "gmail-table"
# htmx trigger names allow only [_$a-zA-Z0-9]
CHANGED = {"gmailChanged": True}
STATUS_OPTIONS = [("", "Tất cả"), *((s, STATUS_LABELS[s]) for s in STATUSES)]
TOTP_OPTIONS = [("", "Tất cả"), ("yes", "Có 2FA"), ("no", "Chưa có 2FA")]


def list_context(db: Session, filters: GmailFilter, page: int) -> dict[str, Any]:
    return {
        "page": list_accounts(db, filters, page),
        "params": filters.params(),
        "filters": filters,
        "status_options": STATUS_OPTIONS,
        "totp_options": TOTP_OPTIONS,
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
    context = list_context(db, GmailFilter(q, status, totp), parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "gmail/_table.html", **context)
    return render(request, "gmail/gmail.html", **context)


def _get(db: Session, account_id: int) -> GmailAccount:
    account = get_account(db, account_id)
    if account is None:
        raise HTTPException(status_code=404)
    return account
