import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.config import Settings
from app.main import create_app
from app.modules.identity.models import User
from app.modules.identity.sessions import COOKIE
from app.tools import reset_password
from tests.conftest import create_user, login_as, make_settings

BOOT_PASSWORD = "mat-khau-khoi-tao"


def boot_settings(tmp_path: Path, template: Path, **extra: str) -> Settings:
    base = make_settings(tmp_path, template)
    return base.model_copy(update=extra)


def users(app) -> list[User]:  # type: ignore[no-untyped-def]
    with app.state.sessionmaker() as db:
        found = list(db.scalars(select(User)))
        _ = [[r.key for r in u.roles] for u in found]
        return found


def test_first_admin_is_created_once(tmp_path: Path, migrated_db_template: Path) -> None:
    settings = boot_settings(
        tmp_path, migrated_db_template, admin_email="Boss@Example.com", admin_password=BOOT_PASSWORD
    )

    first = create_app(settings)
    create_app(settings)  # a restart must not add a second admin

    created = users(first)
    assert [u.email for u in created] == ["boss@example.com"]
    assert [r.key for r in created[0].roles] == ["admin"]
    assert created[0].must_change_password is True
    assert first.state.passwords.verify(BOOT_PASSWORD, created[0].password_hash)


def test_env_is_ignored_once_users_exist(tmp_path: Path, migrated_db_template: Path) -> None:
    plain = create_app(make_settings(tmp_path, migrated_db_template))
    create_user(plain, "co-san@example.com")

    again = create_app(
        plain.state.settings.model_copy(
            update={"admin_email": "moi@example.com", "admin_password": BOOT_PASSWORD}
        )
    )

    assert [u.email for u in users(again)] == ["co-san@example.com"]


@pytest.mark.parametrize(
    "extra",
    [
        {"admin_email": "boss@example.com", "admin_password": "ngan"},
        {"admin_email": "boss@example.com"},
        {"admin_password": BOOT_PASSWORD},
        {"admin_email": "khong-phai-email", "admin_password": BOOT_PASSWORD},
    ],
)
def test_bad_first_admin_settings_are_named(extra: dict[str, str]) -> None:
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, env="test", **extra)

    assert "SC_ADMIN_" in str(error.value)


def test_login_page_explains_how_to_create_the_first_admin(
    anon_client: TestClient, make_user
) -> None:  # type: ignore[no-untyped-def]
    assert "SC_ADMIN_EMAIL" in anon_client.get("/login").text

    make_user()

    assert "SC_ADMIN_EMAIL" not in anon_client.get("/login").text


def test_reset_password_tool(
    app, anon_client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:  # type: ignore[no-untyped-def]
    user = create_user(app, "an@example.com", password="mat-khau-cu-dai")
    old = login_as(app, anon_client, user)

    assert reset_password.main(["khong-co@example.com"], settings=app.state.settings) == 1
    assert reset_password.main(["AN@example.com"], settings=app.state.settings) == 0

    temp = re.search(r"Mật khẩu tạm cho an@example.com: (\S+)", capsys.readouterr().out).group(1)  # type: ignore[union-attr]
    with app.state.sessionmaker() as db:
        loaded = db.get(User, user.id)
        assert loaded.must_change_password is True  # type: ignore[union-attr]
        assert app.state.passwords.verify(temp, loaded.password_hash)  # type: ignore[union-attr]
    anon_client.cookies.set(COOKIE, old.token)
    assert anon_client.get("/", follow_redirects=False).status_code == 303
