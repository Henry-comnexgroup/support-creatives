import itertools

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.models import GmailAccount
from app.modules.identity.models import Permission, Role
from app.modules.identity.service_roles import effective_permissions
from app.modules.profiles.models import Profile, ProfileGmailAccount
from app.modules.proxies import service as proxy_service
from app.modules.proxies.models import Proxy
from tests.conftest import MakeUser

_keys = itertools.count(1)


def add_proxy(db: Session, host: str = "10.0.0.1") -> Proxy:
    proxy = Proxy(scheme="http", host=host, port=8080)
    db.add(proxy)
    db.commit()
    return proxy


def add_gmail(db: Session, email: str = "ban.hang@gmail.com") -> GmailAccount:
    account = GmailAccount(email=email, password_encrypted="x")
    db.add(account)
    db.commit()
    return account


def add_profile(db: Session, name: str = "Máy 1", **values: object) -> Profile:
    n = next(_keys)
    profile = Profile(
        **(
            {
                "name": name,
                "name_key": name.strip().lower(),
                "os": "windows",
                "fingerprint": b"packed",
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


def test_defaults(db: Session) -> None:
    profile = add_profile(db)

    assert profile.notes == "" and profile.proxy_id is None and profile.last_opened_at is None
    assert profile.created_by_id is None and profile.user_agent == "" and profile.gpu_renderer == ""
    assert profile.created_at is not None and profile.updated_at is not None
    assert profile.fingerprint_created_at is not None
    assert "packed" not in repr(profile)


def test_name_key_and_data_key_are_unique(db: Session) -> None:
    add_profile(db, "Máy 1", data_key="a" * 32)

    with pytest.raises(IntegrityError):
        add_profile(db, "MÁY 1 ", name_key="máy 1", data_key="b" * 32)
    db.rollback()
    with pytest.raises(IntegrityError):
        add_profile(db, "Máy 2", data_key="a" * 32)


def test_one_gmail_account_cannot_belong_to_two_profiles(db: Session) -> None:
    first, second = add_profile(db, "A"), add_profile(db, "B")
    account = add_gmail(db)
    link(db, first, account)

    with pytest.raises(IntegrityError):
        link(db, second, account)


def test_a_profile_may_hold_many_accounts(db: Session) -> None:
    profile = add_profile(db)
    for email in ("a@gmail.com", "b@gmail.com", "c@gmail.com"):
        link(db, profile, add_gmail(db, email))

    assert len(db.scalars(select(ProfileGmailAccount)).all()) == 3


def test_deleting_a_profile_deletes_its_links_and_frees_the_accounts(db: Session) -> None:
    profile = add_profile(db)
    account = add_gmail(db)
    link(db, profile, account)

    db.delete(profile)
    db.commit()

    assert db.scalars(select(ProfileGmailAccount)).all() == []
    assert db.get(GmailAccount, account.id) is not None


def test_the_database_itself_cascades_a_plain_sql_delete(db: Session) -> None:
    profile = add_profile(db)
    link(db, profile, add_gmail(db))

    db.execute(text("DELETE FROM profiles"))
    db.commit()

    assert db.scalars(select(ProfileGmailAccount)).all() == []


def test_a_proxy_in_use_cannot_be_removed_by_sql(db: Session) -> None:
    proxy = add_proxy(db)
    add_profile(db, proxy_id=proxy.id)

    with pytest.raises(IntegrityError):
        db.execute(text("DELETE FROM proxies WHERE id = :id"), {"id": proxy.id})


def test_a_gmail_account_in_use_cannot_be_removed_by_sql(db: Session) -> None:
    account = add_gmail(db)
    link(db, add_profile(db), account)

    with pytest.raises(IntegrityError):
        db.execute(text("DELETE FROM gmail_accounts WHERE id = :id"), {"id": account.id})


def test_removing_a_user_keeps_the_profile_and_forgets_who(
    db: Session, make_user: MakeUser
) -> None:
    user = make_user()
    profile = add_profile(db, created_by_id=user.id)

    db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db.commit()
    db.expire_all()

    assert profile.created_by_id is None


def test_proxies_and_gmail_count_the_profiles_that_use_them(db: Session) -> None:
    shared = add_proxy(db)
    spare = add_proxy(db, "10.0.0.2")
    first, second = (
        add_profile(db, "A", proxy_id=shared.id),
        add_profile(db, "B", proxy_id=shared.id),
    )
    mine, other = add_gmail(db, "mine@gmail.com"), add_gmail(db, "other@gmail.com")
    link(db, first, mine)

    assert proxy_service.usage_count(db, shared.id) == 2
    assert proxy_service.usage_count(db, spare.id) == 0
    assert gmail_service.usage_count(db, mine.id) == 1
    assert gmail_service.usage_count(db, other.id) == 0
    assert second.proxy_id == shared.id


def test_members_may_view_and_manage_profiles_by_default(db: Session, make_user: MakeUser) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()
    ordinary = make_user(roles=("member",))

    assert db.get(Permission, "profiles.view") is not None
    assert db.get(Permission, "profiles.manage") is not None
    assert {"profiles.view", "profiles.manage"} <= {p.key for p in member.permissions}
    assert {"profiles.view", "profiles.manage"} <= set(effective_permissions(ordinary))
