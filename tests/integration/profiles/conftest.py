import copy
import itertools
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity.models import User
from app.modules.profiles import fingerprint, service
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.profiles.service import ProfileForm
from app.modules.proxies.models import Proxy

SAMPLE: dict[str, Any] = json.loads(
    (Path(__file__).parents[2] / "fixtures" / "profiles" / "fingerprint-windows.json").read_text(
        encoding="utf-8"
    )
)


class FakeGenerator:
    """Stands in for Camoucat: a different small fingerprint on every call."""

    def __init__(self) -> None:
        self.calls: list[str] = []

    def __call__(self, os: str) -> dict[str, Any]:
        self.calls.append(os)
        fp = copy.deepcopy(SAMPLE)
        fp["navigator"]["userAgent"] = f"Mozilla/5.0 (fake {os} #{len(self.calls)}) Firefox/146.0"
        return fp


@pytest.fixture
def generator() -> FakeGenerator:
    return FakeGenerator()


@pytest.fixture
def admin(make_user: Callable[..., User]) -> User:
    return make_user(name="Quản Trị Viên", roles=("admin",))


_keys = itertools.count(1)


def add_proxy(db: Session, host: str = "10.0.0.1", **values: object) -> Proxy:
    proxy = Proxy(**({"scheme": "http", "host": host, "port": 8080} | values))
    db.add(proxy)
    db.commit()
    return proxy


def add_gmail(db: Session, email: str = "ban.hang@gmail.com") -> GmailAccount:
    account = GmailAccount(email=email, password_encrypted="x")
    db.add(account)
    db.commit()
    return account


def add_profile(db: Session, name: str = "Máy 1", **values: object) -> Profile:
    """A row straight into the table, without a fingerprint made by the generator."""
    n = next(_keys)
    profile = Profile(
        **(
            {
                "name": name,
                "name_key": name.strip().lower(),
                "os": "windows",
                "fingerprint": fingerprint.pack(SAMPLE),
                "data_key": f"{n:032x}",
            }
            | values
        )
    )
    db.add(profile)
    db.commit()
    return profile


def link(db: Session, profile: Profile, account: GmailAccount) -> None:
    db.add(ProfileGmailAccount(profile_id=profile.id, gmail_account_id=account.id))
    db.commit()


def make_profile(
    app: FastAPI,
    actor: User,
    generator: FakeGenerator,
    name: str = "Máy 1",
    os: str = "linux",
    **fields: Any,
) -> int:
    """New profiles are always Linux; os says what an older profile would have been."""
    with app.state.sessionmaker() as db:
        form = ProfileForm(name=name, **fields)
        profile = service.create_profile(db, app.state.settings, actor, form, generator)
        if os != profile.os:
            profile.os = os
            db.commit()
        return profile.id


# ---------- real proxy checks against local servers (no internet) ----------


@pytest.fixture(scope="session")
def ip_url() -> Iterator[str]:
    from tests.support import proxies as servers

    with servers.ip_echo_server() as port:
        yield f"http://127.0.0.1:{port}"


@pytest.fixture(scope="session")
def http_proxy_port() -> Iterator[int]:
    from tests.support import proxies as servers

    with servers.http_proxy() as port:
        yield port


@pytest.fixture
def checking(app: FastAPI, ip_url: str) -> FastAPI:
    """Point the app's proxy checks at the local IP echo server instead of the internet."""
    app.state.settings = app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 5}
    )
    return app
