import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.modules.identity.models import User
from app.modules.xpaths.models import XPath, XPathCode, XPathRevision
from tests.conftest import MakeUser, create_user

EMAIL_INPUT = '//input[@type="email"]'


@pytest.fixture
def admin(make_user: MakeUser) -> User:
    return make_user(name="Quản Trị Viên", roles=("admin",))


def seed_xpath(
    db: Session, actor: User, code: str, value: str = EMAIL_INPUT, description: str = ""
) -> XPath:
    """Store an XPath under a code of the test's choosing (create_xpath always makes its own)."""
    xpath = XPath(code=code, value=value, description=description, updated_by_id=actor.id)
    xpath.revisions.append(XPathRevision(value=value, changed_by_id=actor.id))
    db.add_all([XPathCode(code=code), xpath])
    db.commit()
    return xpath


def add_xpath(
    app: FastAPI,
    actor: User,
    code: str = "gmail.login.email_input",
    value: str = EMAIL_INPUT,
    description: str = "",
) -> int:
    with app.state.sessionmaker() as db:
        return seed_xpath(db, actor, code, value, description).id


def make_admin(app: FastAPI, name: str = "Quản Trị Viên") -> User:
    return create_user(app, name=name, roles=("admin",))
