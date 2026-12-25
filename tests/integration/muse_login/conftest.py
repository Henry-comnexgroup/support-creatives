"""muse-login: an app with the fake launcher showing a scripted muse.ai, and Gmail to log in."""

import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import pytest
from fastapi import FastAPI

from app.crypto import Cipher
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.profiles.models import Profile, ProfileGmailAccount
from tests.conftest import create_user
from tests.integration.profiles.conftest import add_profile
from tests.integration.proxies.conftest import add_proxy
from tests.integration.proxies.conftest import http_proxy_port as http_proxy_port
from tests.integration.proxies.conftest import ip_url as ip_url
from tests.integration.xpaths.conftest import seed_xpath
from tests.support.browser import FakeLauncher
from tests.support.muse_browser import MuseSite, value_of, xpaths

PASSWORD = "mat-khau-gmail-1"


def wait_until(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("condition not met in time")


@pytest.fixture
def site() -> MuseSite:
    return MuseSite(status=401).login_page()


@pytest.fixture
def launcher(site: MuseSite) -> FakeLauncher:
    return FakeLauncher(context_factory=site.context)


@pytest.fixture
def muse_app(app: FastAPI, launcher: FakeLauncher, ip_url: str) -> Iterator[FastAPI]:
    """Fake launcher, local proxy checks, every XPath code the module uses in the store."""
    app.state.browser_launcher_factory = lambda: launcher
    app.state.settings = app.state.settings.model_copy(
        update={
            "browser_min_free_disk_mb": 1,
            "browser_min_free_shm_mb": 1,
            "proxy_check_url": f"{ip_url}/ip",
            "proxy_check_timeout": 3,
        }
    )
    admin = create_user(app, name="Quản Trị Viên", roles=("admin",))
    with app.state.sessionmaker() as db:
        for code in xpaths():
            seed_xpath(db, admin, code, value_of(code))
    yield app
    for hook in list(app.state.shutdown_hooks):  # what the lifespan does at shutdown
        hook()


@dataclass
class Muse:
    """A Gmail in a profile of its own, with a working proxy: usable for Muse."""

    gmail_id: int
    profile_id: int
    proxy_id: int


@pytest.fixture
def make_muse(muse_app: FastAPI, http_proxy_port: int) -> Callable[..., Muse]:
    proxy_id = add_proxy(muse_app, "127.0.0.1", http_proxy_port)
    counter = iter(range(1, 1000))

    def make(email: str | None = None, *, status: str = "active", proxy: bool = True) -> Muse:
        n = next(counter)
        cipher: Cipher = muse_app.state.cipher
        with muse_app.state.sessionmaker() as db:
            account = GmailAccount(
                email=email or f"muse{n}@gmail.com",
                password_encrypted=cipher.encrypt(PASSWORD),
                status=status,
            )
            profile: Profile = add_profile(db, f"P{n}", proxy_id=proxy_id if proxy else None)
            db.add(account)
            db.flush()
            db.add(ProfileGmailAccount(profile_id=profile.id, gmail_account_id=account.id))
            db.commit()
            return Muse(account.id, profile.id, proxy_id)

    return make
