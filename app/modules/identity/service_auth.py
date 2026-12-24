"""Checking a login: password, lockout after repeated failures, where to go next."""

from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.modules.identity import clock
from app.modules.identity.models import LoginAttempt, User
from app.modules.identity.passwords import Passwords

EMAIL_FAILURE_LIMIT = 5
IP_FAILURE_LIMIT = 20
LOCK_WINDOW = timedelta(minutes=15)
KEEP_ATTEMPTS = timedelta(days=30)

GENERIC_ERROR = "Email hoặc mật khẩu không đúng."
LOCKED_ERROR = "Đăng nhập sai quá nhiều lần. Thử lại sau 15 phút."


class LoginRejectedError(Exception):
    def __init__(self, message: str, *, locked: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.locked = locked


def safe_next(value: str | None) -> str:
    """Follow only same-site paths; anything else (or the login page itself) goes home."""
    if (
        not value
        or not value.startswith("/")
        or value.startswith(("//", "/\\"))
        or any(c in value for c in "\r\n")
        or value.split("?", 1)[0] == "/login"
    ):
        return "/"
    return value


def _recent_failures(db: Session, column: object, value: str) -> int:
    since = clock.now() - LOCK_WINDOW
    return (
        db.scalar(
            select(func.count())
            .select_from(LoginAttempt)
            .where(column == value, LoginAttempt.succeeded.is_(False), LoginAttempt.at > since)
        )
        or 0
    )


def is_locked(db: Session, email: str, ip: str) -> bool:
    return (
        _recent_failures(db, LoginAttempt.email, email) >= EMAIL_FAILURE_LIMIT
        or _recent_failures(db, LoginAttempt.ip, ip) >= IP_FAILURE_LIMIT
    )


def authenticate(db: Session, passwords: Passwords, email: str, password: str, ip: str) -> User:
    email = email.strip().lower()[:254]
    if is_locked(db, email, ip):
        raise LoginRejectedError(LOCKED_ERROR, locked=True)

    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        passwords.dummy_verify(password)
        ok = False
    else:
        ok = passwords.verify(password, user.password_hash) and user.is_active

    now = clock.now()
    db.add(LoginAttempt(at=now, email=email, ip=ip[:64], succeeded=ok))
    db.execute(delete(LoginAttempt).where(LoginAttempt.at < now - KEEP_ATTEMPTS))
    if not ok or user is None:
        db.commit()
        raise LoginRejectedError(GENERIC_ERROR)
    user.last_login_at = now
    db.commit()
    return user
