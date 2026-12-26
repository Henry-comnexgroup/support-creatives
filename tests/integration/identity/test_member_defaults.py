"""D27: the member role holds chat and the media store only (SPEC-amend-d26-d31.md)."""

from collections.abc import Callable

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.main import create_app
from app.modules.identity.models import Permission, Role, User
from tests.conftest import MakeUser

# D27, D31; D32 adds muse.use
MEMBER_KEYS = {"chat.use", "media.view", "media.upload", "media.manage", "muse.use"}


def member_keys(db: Session) -> set[str]:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    return {p.key for p in member.permissions}


def test_a_new_database_gives_member_chat_and_media_only(db: Session) -> None:
    assert member_keys(db) == MEMBER_KEYS


def test_a_member_sees_chat_and_the_media_store_only(
    make_user: MakeUser, client_as: Callable[[User], TestClient]
) -> None:
    member = client_as(make_user(roles=("member",)))

    home = member.get("/").text
    links = {
        href
        for href in ("/chat", "/media", "/proxies", "/gmail", "/profiles", "/xpaths")
        if f'href="{href}"' in home
    }
    assert links == {"/chat", "/media"}
    for path in ("/chat", "/media", "/account"):
        assert member.get(path).status_code == 200, path
    for path in ("/proxies", "/gmail", "/profiles", "/xpaths", "/users"):
        assert member.get(path).status_code == 403, path
    assert member.post("/browser/1/open").status_code == 403


def test_a_permission_an_admin_gives_back_survives_a_restart(app: FastAPI, db: Session) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    member.permissions.append(db.get(Permission, "proxies.view"))
    db.commit()

    restarted = create_app(app.state.settings)  # the startup sync runs again on the same database
    with restarted.state.sessionmaker() as again:
        assert member_keys(again) == MEMBER_KEYS | {"proxies.view"}
