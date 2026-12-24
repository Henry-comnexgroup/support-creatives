"""Create the first admin from SC_ADMIN_EMAIL / SC_ADMIN_PASSWORD while there are no users."""

import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.modules.identity.models import Role, User
from app.modules.identity.passwords import Passwords

logger = logging.getLogger(__name__)


def has_users(db: Session) -> bool:
    return bool(db.scalar(select(func.count()).select_from(User)))


def ensure_first_admin(db: Session, settings: Settings, passwords: Passwords) -> None:
    if has_users(db):
        if settings.admin_email or settings.admin_password:
            logger.info(
                "Đã có tài khoản: bỏ qua SC_ADMIN_EMAIL/SC_ADMIN_PASSWORD (có thể xóa khỏi .env)."
            )
        return
    if not (settings.admin_email and settings.admin_password):
        logger.warning(
            "Chưa có tài khoản nào. Đặt SC_ADMIN_EMAIL và SC_ADMIN_PASSWORD rồi khởi động lại."
        )
        return
    admin = db.scalars(select(Role).where(Role.key == "admin")).one()
    user = User(
        email=settings.admin_email,
        name="Quản trị viên",
        password_hash=passwords.hash(settings.admin_password),
        roles=[admin],
        must_change_password=True,
    )
    db.add(user)
    db.commit()
    logger.info("Đã tạo tài khoản quản trị đầu tiên: %s", user.email)
