"""Managing users: create, edit, lock, reset passwords."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.identity import sessions
from app.modules.identity.models import Role, User
from app.modules.identity.passwords import Passwords, generate_temporary
from app.pagination import Page, paginate
from app.text import search_key

NAME_MAX = 100


def reset_password(db: Session, passwords: Passwords, user: User) -> str:
    """Give the user a new temporary password (returned once), force a change, end every session."""
    temporary = generate_temporary()
    user.password_hash = passwords.hash(temporary)
    user.must_change_password = True
    db.commit()
    sessions.revoke_all(db, user.id)
    return temporary


def validate_name(name: str) -> str:
    name = " ".join(name.split())
    if not name:
        raise ValueError("Tên không được để trống.")
    if len(name) > NAME_MAX:
        raise ValueError(f"Tên tối đa {NAME_MAX} ký tự.")
    return name


def list_users(
    db: Session, *, q: str = "", role: str = "", status: str = "", page: int = 1
) -> Page:
    stmt = select(User)
    if key := search_key(q.strip()):
        stmt = stmt.where(
            or_(
                func.sc_search_key(User.name).contains(key, autoescape=True),
                func.sc_search_key(User.email).contains(key, autoescape=True),
            )
        )
    if role:
        stmt = stmt.where(User.roles.any(Role.key == role))
    if status == "active":
        stmt = stmt.where(User.is_active.is_(True))
    elif status == "locked":
        stmt = stmt.where(User.is_active.is_(False))
    return paginate(db, stmt.order_by(func.sc_search_key(User.name), User.id), page)
