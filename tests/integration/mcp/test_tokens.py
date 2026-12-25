"""MCP tokens in the database, and /mcp as a Bearer path that needs mcp.use."""

from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.permissions import registry
from app.modules.mcp import tokens
from app.modules.mcp.models import McpToken
from tests.conftest import MakeUser
from tests.integration.identity.conftest import FakeClock
from tests.integration.mcp.conftest import TokenFor, issue_token


def test_create_returns_the_token_once_and_stores_only_its_hash(
    db: Session, make_user: MakeUser, fake_clock: FakeClock
) -> None:
    user = make_user()
    created = tokens.create(db, user.id, "  Laptop  Vũ ", days=90)

    row = db.scalars(select(McpToken)).one()
    assert created.token.startswith("scm_")
    assert row.token_hash == tokens.hash_token(created.token)
    assert created.token not in (row.token_hash, row.prefix, row.label)
    assert row.prefix == created.token[:8]
    assert row.label == "Laptop Vũ"
    assert row.user_id == user.id
    assert row.created_at == fake_clock.current
    assert row.expires_at == fake_clock.current + timedelta(days=90)
    assert row.last_used_at is None


def test_the_same_label_twice_is_refused_but_another_user_may_use_it(
    db: Session, make_user: MakeUser
) -> None:
    first, second = make_user(), make_user()
    tokens.create(db, first.id, "Laptop", days=90)
    with pytest.raises(tokens.TokenError) as error:
        tokens.create(db, first.id, "laptop", days=90)
    assert error.value.message == "Bạn đã có token tên này."
    tokens.create(db, second.id, "Laptop", days=90)


def test_at_most_ten_tokens_per_user(db: Session, make_user: MakeUser) -> None:
    user = make_user()
    for n in range(10):
        tokens.create(db, user.id, f"Máy {n}", days=90)
    with pytest.raises(tokens.TokenError) as error:
        tokens.create(db, user.id, "Máy 11", days=90)
    assert error.value.message == "Mỗi người tối đa 10 token. Hãy thu hồi token không dùng nữa."


def test_verify_returns_the_user_and_permissions(
    db: Session, make_user: MakeUser, fake_clock: FakeClock
) -> None:
    user = make_user("member@example.com")
    created = tokens.create(db, user.id, "Laptop", days=90)

    result = tokens.verify(db, created.token)

    assert result is not None
    found, permissions = result
    assert found.email == "member@example.com"
    assert "chat.use" in permissions
    assert db.scalars(select(McpToken)).one().last_used_at == fake_clock.current


@pytest.mark.parametrize("token", ["", "scm_nope", "not-a-token"])
def test_verify_refuses_unknown_tokens(db: Session, make_user: MakeUser, token: str) -> None:
    tokens.create(db, make_user().id, "Laptop", days=90)
    assert tokens.verify(db, token) is None


def test_verify_refuses_an_expired_token(
    db: Session, make_user: MakeUser, fake_clock: FakeClock
) -> None:
    created = tokens.create(db, make_user().id, "Laptop", days=1)
    fake_clock.advance(days=1, seconds=-1)
    assert tokens.verify(db, created.token) is not None
    fake_clock.advance(seconds=1)
    assert tokens.verify(db, created.token) is None


def test_verify_refuses_a_locked_user(db: Session, make_user: MakeUser) -> None:
    user = make_user(is_active=False)
    created = tokens.create(db, user.id, "Laptop", days=90)
    assert tokens.verify(db, created.token) is None


def test_last_used_is_written_at_most_once_a_minute(
    db: Session, make_user: MakeUser, fake_clock: FakeClock
) -> None:
    created = tokens.create(db, make_user().id, "Laptop", days=90)
    tokens.verify(db, created.token)
    first = fake_clock.current
    fake_clock.advance(seconds=59)
    tokens.verify(db, created.token)
    assert db.scalars(select(McpToken)).one().last_used_at == first
    fake_clock.advance(seconds=1)
    tokens.verify(db, created.token)
    assert db.scalars(select(McpToken)).one().last_used_at == fake_clock.current


def test_revoke_only_touches_the_owners_token(db: Session, make_user: MakeUser) -> None:
    owner, other = make_user(), make_user()
    created = tokens.create(db, owner.id, "Laptop", days=90)

    assert tokens.revoke(db, other.id, created.row.id) is False
    assert tokens.verify(db, created.token) is not None
    assert tokens.revoke(db, owner.id, created.row.id) is True
    assert tokens.verify(db, created.token) is None


def test_revoke_all_and_list(db: Session, make_user: MakeUser, fake_clock: FakeClock) -> None:
    user, other = make_user(), make_user()
    tokens.create(db, user.id, "Cũ", days=90)
    fake_clock.advance(minutes=1)
    tokens.create(db, user.id, "Mới", days=90)
    kept = tokens.create(db, other.id, "Của người khác", days=90)

    assert [row.label for row in tokens.list_for(db, user.id)] == ["Mới", "Cũ"]
    assert tokens.revoke_all(db, user.id) == 2
    assert tokens.list_for(db, user.id) == []
    assert tokens.verify(db, kept.token) is not None


def test_mcp_use_is_declared_for_admins_only() -> None:
    permission = next(p for p in registry if p.key == "mcp.use")
    assert permission.default_roles == ()


def test_mcp_is_a_bearer_path_that_needs_mcp_use(
    app: FastAPI, token_for: TokenFor, make_user: MakeUser
) -> None:
    member, member_token = token_for("chat.use")
    plain = make_user()  # member role: no mcp.use (admins only by default)
    plain_token = issue_token(app, plain)

    with TestClient(app) as client:
        anonymous = client.post("/mcp")
        refused = client.post("/mcp", headers={"Authorization": f"Bearer {plain_token}"})

    assert anonymous.status_code == 401
    assert refused.status_code == 403
    found = app.state.bearer_paths["/mcp"].verifier(app, member_token)
    assert found is not None
    assert found[0].id == member.id
