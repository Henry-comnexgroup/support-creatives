"""/users: the list (users.view) and, in later tasks, the admin actions (users.manage)."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import DbSession
from app.modules.identity.deps import require
from app.modules.identity.models import Role, User
from app.modules.identity.permissions import USERS_VIEW
from app.modules.identity.service_users import list_users
from app.pagination import parse_page
from app.web.render import render

router = APIRouter(prefix="/users", include_in_schema=False)
CanView = Annotated[User, Depends(require(USERS_VIEW))]
TABLE_TARGET = "users-table"
STATUS_OPTIONS = [("", "Tất cả"), ("active", "Hoạt động"), ("locked", "Đã khóa")]


def _all_roles(db: Session) -> list[Role]:
    return list(db.scalars(select(Role).order_by(Role.id)))


def list_context(db: Session, q: str, role: str, status: str, page: int) -> dict[str, Any]:
    roles = _all_roles(db)
    return {
        "page": list_users(db, q=q, role=role, status=status, page=page),
        "params": {"q": q, "role": role, "status": status},
        "q": q,
        "role": role,
        "status": status,
        "role_options": [("", "Tất cả nhóm"), *((r.key, r.name) for r in roles)],
        "status_options": STATUS_OPTIONS,
    }


@router.get("", response_class=HTMLResponse)
def users_page(
    request: Request,
    db: DbSession,
    _user: CanView,
    q: str = "",
    role: str = "",
    status: str = "",
    page: str | None = None,
) -> HTMLResponse:
    context = list_context(db, q, role, status, parse_page(page))
    if request.headers.get("hx-target") == TABLE_TARGET:
        return render(request, "identity/_users_table.html", **context)
    return render(request, "identity/users.html", **context)
