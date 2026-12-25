"""muse-bridge: Gmail usable for Muse, an app with a tool-muse token, the in-memory tool-muse."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from fastapi import FastAPI

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.muse_login.models import MuseAccountRow
from app.modules.profiles.models import ProfileGmailAccount
from tests.integration.profiles.conftest import add_profile
from tests.integration.proxies.conftest import add_proxy
from tests.support.tool_muse_fake import TOKEN, FakeToolMuse

_n = iter(range(1, 10_000))


def add_muse_gmail(
    app: FastAPI,
    email: str | None = None,
    *,
    state: str = "live",
    blocked_until: datetime | None = None,
    block_kind: str = "",
    message: str = "",
) -> int:
    """A Gmail alone in its profile, with a SOCKS5 proxy: usable for Muse (SPEC-muse-login 1)."""
    n = next(_n)
    proxy_id = add_proxy(app, "10.0.0.1", 1000 + n, "socks5", username="u", password="p")
    with app.state.sessionmaker() as db:
        account = GmailAccount(
            email=email or f"muse{n}@gmail.com",
            password_encrypted=app.state.cipher.encrypt("pw"),
            status="active",
        )
        profile = add_profile(db, f"Muse {n}", proxy_id=proxy_id)
        db.add(account)
        db.flush()
        db.add(ProfileGmailAccount(profile_id=profile.id, gmail_account_id=account.id))
        db.add(
            MuseAccountRow(
                gmail_account_id=account.id,
                state=state,
                state_message=message,
                cookies=app.state.cipher.encrypt('[{"name": "hatch_sess", "value": "s"}]'),
                blocked_until=blocked_until,
                block_kind=block_kind,
            )
        )
        db.commit()
        return account.id


@pytest.fixture
def muse_on(app: FastAPI) -> FastAPI:
    """The app with a tool-muse token: the picker shows and conversations may go to Muse."""
    app.state.settings = app.state.settings.model_copy(update={"tool_muse_token": TOKEN})
    return app


@pytest.fixture
def logins(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[int]]:
    """muse-login's background login, recorded instead of opening a browser."""
    started: list[int] = []
    monkeypatch.setattr(
        "app.modules.muse_login.service.start_login", lambda app, gid: started.append(gid) or True
    )
    yield started


@pytest.fixture
def fake_tool_muse() -> FakeToolMuse:
    return FakeToolMuse()
