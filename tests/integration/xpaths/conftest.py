import pytest
from fastapi import FastAPI

from app.modules.identity.models import User
from app.modules.xpaths import service
from app.modules.xpaths.service import XPathForm
from tests.conftest import MakeUser, create_user

EMAIL_INPUT = '//input[@type="email"]'


@pytest.fixture
def admin(make_user: MakeUser) -> User:
    return make_user(name="Quản Trị Viên", roles=("admin",))


def add_xpath(
    app: FastAPI,
    actor: User,
    code: str = "gmail.login.email_input",
    value: str = EMAIL_INPUT,
    description: str = "",
) -> int:
    with app.state.sessionmaker() as db:
        return service.create_xpath(db, actor, XPathForm(code, value, description)).id


def make_admin(app: FastAPI, name: str = "Quản Trị Viên") -> User:
    return create_user(app, name=name, roles=("admin",))
