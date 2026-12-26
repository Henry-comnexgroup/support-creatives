"""mcp: a movable clock, and users with an MCP token."""

from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from fastapi import FastAPI

from app.modules.identity.models import Permission, Role, User
from app.modules.mcp import tokens
from tests.conftest import MakeUser
from tests.integration.identity.conftest import FakeClock


@pytest.fixture
def fake_clock(monkeypatch: pytest.MonkeyPatch) -> FakeClock:
    clock = FakeClock(datetime(2026, 12, 24, 8, 0, tzinfo=UTC))
    monkeypatch.setattr("app.modules.identity.clock.now", clock)
    return clock


def issue_token(app: FastAPI, user: User, label: str = "Laptop") -> str:
    with app.state.sessionmaker() as db:
        return tokens.create(db, user.id, label, days=90).token


TokenFor = Callable[..., tuple[User, str]]


@pytest.fixture
def token_for(app: FastAPI, make_user: MakeUser) -> TokenFor:
    """A user whose only role grants exactly the given permissions (plus mcp.use), and a token."""
    counter = iter(range(1000))

    def _make(*permissions: str, admin: bool = False) -> tuple[User, str]:
        if admin:
            user = make_user(roles=("admin",))
        else:
            key = f"mcp_{next(counter)}"
            with app.state.sessionmaker() as db:
                keys = {"mcp.use", *permissions}
                db.add(Role(key=key, name=key, permissions=[db.get(Permission, k) for k in keys]))
                db.commit()
            user = make_user(roles=(key,))
        return user, issue_token(app, user)

    return _make
