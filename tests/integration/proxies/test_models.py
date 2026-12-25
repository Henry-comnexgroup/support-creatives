import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.identity.models import Role
from app.modules.proxies.models import Proxy


def add(db: Session, **values: object) -> Proxy:
    proxy = Proxy(**({"scheme": "socks5", "host": "45.77.8.9", "port": 1080} | values))
    db.add(proxy)
    db.commit()
    return proxy


def test_defaults_and_labels(db: Session) -> None:
    proxy = add(db)

    assert proxy.status == "unchecked"
    assert proxy.username == ""
    assert proxy.label == "45.77.8.9:1080"
    assert proxy.endpoint == "socks5://45.77.8.9:1080"
    assert add(db, host="h.example.com", name="Nhà cung cấp A").label == "Nhà cung cấp A"


def test_same_scheme_host_port_and_username_is_a_duplicate(db: Session) -> None:
    add(db, username="u1")
    add(db, username="u2")  # another login on the same endpoint is fine

    with pytest.raises(IntegrityError):
        add(db, username="u1")


def test_repr_hides_the_password(db: Session) -> None:
    proxy = add(db, password_encrypted="gAAAA-secret")

    assert "secret" not in repr(proxy)


def test_member_no_longer_gets_the_proxy_permissions_by_default(db: Session) -> None:
    member = db.scalars(select(Role).where(Role.key == "member")).one()

    assert not {"proxies.view", "proxies.manage"} & {p.key for p in member.permissions}  # D27
