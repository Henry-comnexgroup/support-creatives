"""Managing users: create, edit, lock, reset passwords."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.config import EMAIL_FORMAT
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


def display_names(db: Session, ids: Iterable[int]) -> dict[int, str]:
    """Name of each user id, for showing who did something; unknown ids are left out."""
    wanted = set(ids)
    if not wanted:
        return {}
    return {
        user_id: name
        for user_id, name in db.execute(select(User.id, User.name).where(User.id.in_(wanted)))
    }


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


LAST_ADMIN = "Phải còn ít nhất một quản trị viên đang hoạt động."


class UserFormError(Exception):
    """Validation failed; `errors` maps form field names to messages shown next to them."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


@dataclass(slots=True)
class UserForm:
    name: str = ""
    email: str = ""
    roles: list[str] = field(default_factory=lambda: ["member"])

    @classmethod
    def of(cls, user: User) -> "UserForm":
        return cls(user.name, user.email, [role.key for role in user.roles])


def _is_admin(user: User) -> bool:
    return any(role.is_system for role in user.roles)


def active_admin_count(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.is_active.is_(True), User.roles.any(Role.is_system.is_(True)))
        )
        or 0
    )


def is_last_active_admin(db: Session, user: User) -> bool:
    return user.is_active and _is_admin(user) and active_admin_count(db) <= 1


def _clean(
    db: Session, form: UserForm, *, user_id: int | None = None
) -> tuple[str, str, list[Role]]:
    errors: dict[str, str] = {}
    name = ""
    try:
        name = validate_name(form.name)
    except ValueError as error:
        errors["name"] = str(error)
    email = form.email.strip().lower()
    if not EMAIL_FORMAT.match(email) or len(email) > 254:
        errors["email"] = "Email không hợp lệ."
    elif db.scalar(select(User.id).where(User.email == email, User.id != user_id)) is not None:
        errors["email"] = "Email này đã có tài khoản."
    roles = list(db.scalars(select(Role).where(Role.key.in_(form.roles)).order_by(Role.id)))
    if not roles:
        errors["roles"] = "Chọn ít nhất một nhóm quyền."
    if errors:
        raise UserFormError(errors)
    return name, email, roles


def create_user(db: Session, passwords: Passwords, form: UserForm) -> tuple[User, str]:
    """Create the account with a temporary password; the password is returned once, never stored."""
    name, email, roles = _clean(db, form)
    temporary = generate_temporary()
    user = User(
        name=name,
        email=email,
        roles=roles,
        password_hash=passwords.hash(temporary),
        must_change_password=True,
    )
    db.add(user)
    db.commit()
    return user, temporary


def update_user(db: Session, user: User, form: UserForm) -> None:
    name, email, roles = _clean(db, form, user_id=user.id)
    if is_last_active_admin(db, user) and not any(role.is_system for role in roles):
        raise UserFormError({"roles": LAST_ADMIN})
    user.name, user.email, user.roles = name, email, roles
    db.commit()


def role_choices(db: Session) -> Sequence[Role]:
    return list(db.scalars(select(Role).order_by(Role.id)))


class UserActionError(Exception):
    """The action is not allowed; the message is shown to the admin as an error toast."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def lock_user(db: Session, user: User, actor: User) -> None:
    if user.id == actor.id:
        raise UserActionError("Bạn không thể tự khóa tài khoản của mình.")
    if is_last_active_admin(db, user):
        raise UserActionError(LAST_ADMIN)
    user.is_active = False
    db.commit()
    sessions.revoke_all(db, user.id)


def unlock_user(db: Session, user: User) -> None:
    user.is_active = True
    db.commit()


def admin_reset_password(db: Session, passwords: Passwords, user: User, actor: User) -> str:
    if user.id == actor.id:
        raise UserActionError("Hãy đổi mật khẩu của bạn ở trang Tài khoản của tôi.")
    return reset_password(db, passwords, user)
