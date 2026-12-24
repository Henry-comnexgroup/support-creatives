from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.gmail_accounts import service
from app.modules.gmail_accounts.service import GmailForm
from app.modules.identity.models import Permission, Role

RFC_SECRET = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"


@pytest.fixture
def in_use() -> Iterator[set[int]]:
    """Pretend some accounts are given to profiles."""
    used: set[int] = set()
    unregister = service.register_usage_counter(
        lambda _db, account_id: 1 if account_id in used else 0
    )
    yield used
    unregister()


def add_account(app: FastAPI, email: str = "ban.hang@gmail.com", **fields: str) -> int:
    values = {"password": "mat-khau-1"} | fields
    with app.state.sessionmaker() as db:
        return service.create_account(db, app.state.cipher, GmailForm(email=email, **values)).id


@pytest.fixture
def client_with(app: FastAPI, make_user, client_as):  # type: ignore[no-untyped-def]
    """Open a logged-in client whose only role grants exactly the given permissions."""
    counter = iter(range(1000))

    def _open(*permissions: str) -> TestClient:
        key = f"gmail_test_{next(counter)}"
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
