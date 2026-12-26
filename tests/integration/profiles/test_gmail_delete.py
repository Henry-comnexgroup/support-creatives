"""D34: deleting a Gmail account also deletes the profile that holds only it."""

import json
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity.models import User
from app.modules.profiles import service, storage
from app.modules.profiles.models import Profile
from tests.integration.profiles.conftest import (
    FakeGenerator,
    add_gmail,
    add_profile,
    link,
    make_profile,
)


@pytest.fixture(autouse=True)
def fake_generator(app: FastAPI, generator: FakeGenerator) -> None:
    app.state.fingerprint_generator = generator


@pytest.fixture
def busy() -> Iterator[Callable[[int], None]]:
    """Make the browser look open for the given profile, as browser-runtime will."""
    blocked: set[int] = set()
    undo = service.register_delete_guard(
        lambda profile_id: "Đang mở trình duyệt" if profile_id in blocked else None
    )
    yield blocked.add
    undo()


def toast_of(response: Any) -> dict[str, Any]:
    return json.loads(response.headers["HX-Trigger"])["sc:toast"]


def gone(db: Session, model: type, row_id: int) -> bool:
    db.expire_all()
    return db.get(model, row_id) is None


def own_profile(
    app: FastAPI, admin: User, generator: FakeGenerator, db: Session
) -> tuple[int, int]:
    """A Gmail account with a profile of its own (a real one, with a data folder)."""
    account = add_gmail(db, "a@gmail.com")
    profile_id = make_profile(app, admin, generator, "a@gmail.com", gmail_ids=[account.id])
    return account.id, profile_id


def test_delete_a_gmail_with_its_own_profile(
    app: FastAPI, client: TestClient, db: Session, admin: User, generator: FakeGenerator
) -> None:
    account_id, profile_id = own_profile(app, admin, generator, db)
    key = db.get(Profile, profile_id).data_key  # type: ignore[union-attr]
    folder = storage.data_dir(app.state.settings.data_dir, key)
    assert folder.is_dir()
    page = client.get("/gmail").text
    assert (
        'hx-confirm="Xóa a@gmail.com và profile “a@gmail.com” (cả thư mục dữ liệu, cookie)?"'
        in page
    )

    response = client.post(f"/gmail/{account_id}/delete")

    assert response.status_code == 200
    assert toast_of(response)["message"] == (
        "Đã xóa tài khoản a@gmail.com và profile “a@gmail.com”."
    )
    assert gone(db, GmailAccount, account_id)
    assert gone(db, Profile, profile_id)
    assert not folder.exists()


def test_an_open_profile_keeps_both(
    app: FastAPI,
    client: TestClient,
    db: Session,
    admin: User,
    generator: FakeGenerator,
    busy: Callable[[int], None],
) -> None:
    account_id, profile_id = own_profile(app, admin, generator, db)
    busy(profile_id)

    response = client.post(f"/gmail/{account_id}/delete")

    assert response.status_code == 409
    assert toast_of(response)["message"] == "Đang mở trình duyệt"
    assert not gone(db, GmailAccount, account_id)
    assert not gone(db, Profile, profile_id)


def test_a_shared_profile_keeps_both(client: TestClient, db: Session) -> None:
    shared = add_profile(db, "Máy chung")
    a, b = add_gmail(db, "a@gmail.com"), add_gmail(db, "b@gmail.com")
    link(db, shared, a)
    link(db, shared, b)
    assert 'hx-confirm="Xóa tài khoản a@gmail.com?"' in client.get("/gmail").text

    response = client.post(f"/gmail/{a.id}/delete")

    assert response.status_code == 409
    assert toast_of(response)["message"] == (
        "Tài khoản a@gmail.com thuộc profile “Máy chung” có 2 Gmail. Gỡ khỏi profile trước khi xóa."
    )
    assert not gone(db, GmailAccount, a.id)
    assert not gone(db, Profile, shared.id)


def test_without_profiles_manage_the_old_rule_holds(
    app: FastAPI,
    db: Session,
    admin: User,
    generator: FakeGenerator,
    client_with: Callable[..., TestClient],
) -> None:
    account_id, profile_id = own_profile(app, admin, generator, db)
    manager = client_with("gmail.view", "gmail.manage", "profiles.view")

    response = manager.post(f"/gmail/{account_id}/delete")

    assert response.status_code == 409
    assert "Gỡ khỏi profile trước khi xóa" in toast_of(response)["message"]
    assert not gone(db, Profile, profile_id)


def test_bulk_delete_mixes_the_three_cases(
    app: FastAPI, client: TestClient, db: Session, admin: User, generator: FakeGenerator
) -> None:
    free = add_gmail(db, "free@gmail.com")
    own_id, profile_id = own_profile(app, admin, generator, db)
    shared = add_profile(db, "Máy chung")
    c, d = add_gmail(db, "c@gmail.com"), add_gmail(db, "d@gmail.com")
    link(db, shared, c)
    link(db, shared, d)
    assert "Gmail có profile riêng" in client.get("/gmail").text

    response = client.post("/gmail/bulk-delete", data={"ids": [free.id, own_id, c.id]})

    assert toast_of(response)["message"] == (
        "Đã xóa 2 tài khoản, kèm 1 profile riêng. Giữ lại 1 tài khoản đang gán cho profile."
    )
    assert gone(db, GmailAccount, free.id)
    assert gone(db, GmailAccount, own_id)
    assert gone(db, Profile, profile_id)
    assert not gone(db, GmailAccount, c.id)
    assert not gone(db, Profile, shared.id)
