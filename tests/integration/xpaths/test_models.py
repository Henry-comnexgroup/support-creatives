import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission, Role
from app.modules.identity.service_roles import effective_permissions
from app.modules.xpaths.models import XPath, XPathRevision
from tests.conftest import MakeUser


def add(db: Session, code: str = "gmail.login.email_input", **values: object) -> XPath:
    xpath = XPath(**({"code": code, "value": '//input[@type="email"]'} | values))
    db.add(xpath)
    db.commit()
    return xpath


def revision_count(db: Session) -> int:
    return len(db.scalars(select(XPathRevision.id)).all())


def test_defaults(db: Session) -> None:
    xpath = add(db)

    assert xpath.description == "" and xpath.updated_by_id is None
    assert xpath.created_at is not None and xpath.updated_at is not None


def test_code_is_unique(db: Session) -> None:
    add(db)

    with pytest.raises(IntegrityError):
        add(db)


def test_deleting_an_xpath_deletes_its_history(db: Session) -> None:
    kept = add(db, "gmail.keep.me")
    gone = add(db, "gmail.login.email_input")
    db.add_all(
        [XPathRevision(xpath_id=gone.id, value="//a"), XPathRevision(xpath_id=kept.id, value="//b")]
    )
    db.commit()

    db.delete(gone)
    db.commit()

    assert [r.value for r in db.scalars(select(XPathRevision))] == ["//b"]


def test_the_database_itself_cascades_a_plain_sql_delete(db: Session) -> None:
    xpath = add(db)
    db.add(XPathRevision(xpath_id=xpath.id, value="//a"))
    db.commit()

    db.execute(text("DELETE FROM xpaths"))
    db.commit()

    assert revision_count(db) == 0


def test_removing_a_user_keeps_the_data_and_forgets_who(db: Session, make_user: MakeUser) -> None:
    user = make_user()
    xpath = add(db, updated_by_id=user.id)
    db.add(XPathRevision(xpath_id=xpath.id, value="//a", changed_by_id=user.id))
    db.commit()

    db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db.commit()
    db.expire_all()

    assert xpath.updated_by_id is None
    assert db.scalars(select(XPathRevision)).one().changed_by_id is None


def test_only_admins_hold_the_xpath_permissions_by_default(
    db: Session, make_user: MakeUser
) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    admin = make_user(roles=("admin",))
    ordinary = make_user(roles=("member",))

    assert db.get(Permission, "xpaths.view") is not None
    assert db.get(Permission, "xpaths.manage") is not None
    assert not [p.key for p in member.permissions if p.key.startswith("xpaths.")]
    assert "xpaths.manage" in effective_permissions(admin)
    assert "xpaths.view" not in effective_permissions(ordinary)
