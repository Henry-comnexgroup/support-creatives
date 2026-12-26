from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.orm import Session

from app.modules.identity.models import Role, User


def make_user(
    db: Session, email: str, name: str = "Người Dùng", roles: list[Role] | None = None
) -> User:
    user = User(email=email, name=name, password_hash="x", roles=roles or [])
    db.add(user)
    db.commit()
    return user


def test_migration_seeds_the_admin_and_member_roles(db: Session) -> None:
    roles = {role.key: role for role in db.scalars(select(Role))}

    assert set(roles) == {"admin", "member"}
    assert roles["admin"].is_system is True
    assert roles["member"].is_system is False
    assert roles["admin"].name == "Quản trị viên"
    assert roles["member"].name == "Thành viên"


def test_email_is_stored_lowercase_and_unique_ignoring_case(db: Session) -> None:
    user = make_user(db, "  An.Vo@Example.COM ")

    assert user.email == "an.vo@example.com"
    with pytest.raises(IntegrityError):
        make_user(db, "AN.VO@example.com")


def test_timestamps_come_back_as_utc_aware_datetimes(db: Session) -> None:
    user = make_user(db, "a@example.com")
    db.expire_all()

    loaded = db.get(User, user.id)
    assert loaded is not None
    assert loaded.created_at.tzinfo is UTC


def test_naive_datetimes_are_refused(db: Session) -> None:
    user = make_user(db, "a@example.com")
    user.last_login_at = datetime(2026, 1, 1)

    with pytest.raises(StatementError, match="timezone"):
        db.commit()


def test_a_role_that_still_has_users_cannot_be_deleted(db: Session) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    make_user(db, "a@example.com", roles=[member])

    db.delete(member)
    with pytest.raises(IntegrityError):
        db.commit()


def test_user_repr_hides_the_password_hash(db: Session) -> None:
    user = make_user(db, "a@example.com")
    user.password_hash = "$argon2id$secret"

    assert "argon2" not in repr(user)


@pytest.mark.parametrize(
    ("name", "initials"),
    [("Võ Thành An", "VA"), ("linh", "L"), ("  Trần   Minh  ", "TM")],
)
def test_initials_use_first_and_last_word(name: str, initials: str) -> None:
    assert User(email="x@example.com", name=name).initials == initials


def test_role_label_joins_role_names(db: Session) -> None:
    roles = list(db.scalars(select(Role).order_by(Role.id)))
    user = make_user(db, "a@example.com", roles=roles)

    assert user.role_label == "Quản trị viên, Thành viên"
