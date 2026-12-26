"""Shared pytest configuration and fixtures."""

import itertools
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.migrate import upgrade
from app.modules.identity import sessions as identity_sessions
from app.modules.identity.models import Permission, Role, User


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip tests marked `linux` anywhere but Linux (they run in the Docker test image)."""
    if sys.platform == "linux":
        return
    skip_linux = pytest.mark.skip(
        reason="needs Linux and the Camoucat browser; runs in the Docker test image"
    )
    for item in items:
        if "linux" in item.keywords:
            item.add_marker(skip_linux)


@pytest.fixture(scope="session")
def migrated_db_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Run the real migrations once per session; each test gets a copy of the result."""
    path = tmp_path_factory.mktemp("template") / "template.db"
    upgrade(f"sqlite:///{path.as_posix()}")
    return path


def make_settings(tmp_path: Path, template: Path, env: str = "test") -> Settings:
    database = tmp_path / "app.db"
    shutil.copyfile(template, database)
    keys = {}
    if env != "test":
        keys = {"secret_key": "k" * 48, "encryption_key": Fernet.generate_key().decode()}
    return Settings(
        _env_file=None,
        env=env,
        database_url=f"sqlite:///{database.as_posix()}",
        data_dir=tmp_path / "data",
        browser_headed=False,  # tests never open a window; D20 tests turn it on themselves
        login_min_gap_seconds=0,  # antidetect-audit F3: the pacing tests set their own gap
        **keys,
    )


@pytest.fixture(autouse=True)
def _no_login_pauses(monkeypatch: pytest.MonkeyPatch) -> None:
    """antidetect-audit F3: muse-login types like a person, seconds per login; tests do not wait.
    The pacing tests put their own Pace back."""
    from app.modules.muse_login import actions

    monkeypatch.setattr(actions, "PACE", actions.NO_PACE)


@pytest.fixture
def settings(tmp_path: Path, migrated_db_template: Path) -> Settings:
    return make_settings(tmp_path, migrated_db_template)


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


_emails = itertools.count(1)
MakeUser = Callable[..., User]


def create_user(
    app: FastAPI,
    email: str | None = None,
    *,
    name: str = "Người Dùng",
    roles: tuple[str, ...] = ("member",),
    password: str | None = None,
    must_change_password: bool = False,
    is_active: bool = True,
) -> User:
    with app.state.sessionmaker() as db:
        user = User(
            email=email or f"user{next(_emails)}@example.com",
            name=name,
            password_hash=app.state.passwords.hash(password) if password else "!",
            roles=list(db.scalars(select(Role).where(Role.key.in_(roles)))),
            must_change_password=must_change_password,
            is_active=is_active,
        )
        db.add(user)
        db.commit()
        _ = [role.name for role in user.roles]  # load roles before the session closes
        return user


def login_as(app: FastAPI, client: TestClient, user: User) -> identity_sessions.NewSession:
    """Give the client a live session for user and send its CSRF token on every request."""
    with app.state.sessionmaker() as db:
        loaded = db.get(User, user.id)
        assert loaded is not None
        created = identity_sessions.create_session(
            db, loaded, days=7, ip="testclient", user_agent="pytest"
        )
    client.cookies.set(identity_sessions.COOKIE, created.token)
    client.headers["X-CSRF-Token"] = created.session.csrf_token
    return created


@pytest.fixture
def make_user(app: FastAPI) -> MakeUser:
    return lambda *args, **kwargs: create_user(app, *args, **kwargs)


@pytest.fixture
def anon_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """An admin who is logged in and sends the CSRF header."""
    admin = create_user(app, "admin@example.com", name="Quản Trị Viên", roles=("admin",))
    with TestClient(app) as test_client:
        login_as(app, test_client, admin)
        yield test_client


@pytest.fixture
def client_as(app: FastAPI) -> Iterator[Callable[[User], TestClient]]:
    """Open extra logged-in clients, e.g. a member next to the admin."""
    opened: list[TestClient] = []

    def _open(user: User) -> TestClient:
        test_client = TestClient(app).__enter__()
        opened.append(test_client)
        login_as(app, test_client, user)
        return test_client

    yield _open
    for test_client in opened:
        test_client.__exit__(None, None, None)


@pytest.fixture
def prod_client(tmp_path: Path, migrated_db_template: Path) -> Iterator[TestClient]:
    prod_app = create_app(make_settings(tmp_path, migrated_db_template, "prod"))
    admin = create_user(prod_app, "admin@example.com", roles=("admin",))
    with TestClient(prod_app) as test_client:
        login_as(prod_app, test_client, admin)
        yield test_client


@pytest.fixture
def db(app: FastAPI) -> Iterator[Session]:
    with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
def client_with(
    app: FastAPI, make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> Callable[..., TestClient]:
    """Open a logged-in client whose only role grants exactly the given permissions."""
    counter = iter(range(1000))

    def _open(*permissions: str) -> TestClient:
        key = f"limited_{next(counter)}"
        with app.state.sessionmaker() as db:
            db.add(
                Role(
                    key=key,
                    name=key,
                    permissions=[db.get(Permission, p) for p in permissions],
                )
            )
            db.commit()
        return client_as(make_user(roles=(key,)))

    return _open
