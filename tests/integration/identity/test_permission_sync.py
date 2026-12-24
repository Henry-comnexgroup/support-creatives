from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission as PermissionRow
from app.modules.identity.models import Role, User
from app.modules.identity.permissions import ALL, Permission, PermissionRegistry
from app.modules.identity.service_roles import effective_permissions, sync_permissions


def registry_with(*perms: Permission) -> PermissionRegistry:
    reg = PermissionRegistry()
    for perm in perms:
        reg.declare(perm)
    return reg


VIEW = Permission("proxies.view", "Xem proxy", group="Proxy", default_roles=("member",))
MANAGE = Permission("proxies.manage", "Sửa proxy", group="Proxy")


def role(db: Session, key: str) -> Role:
    return db.scalars(select(Role).where(Role.key == key)).one()


def member_keys(db: Session) -> set[str]:
    db.expire_all()
    return {p.key for p in role(db, "member").permissions}


def test_startup_syncs_identity_permissions(app: FastAPI, db: Session) -> None:
    keys = set(db.scalars(select(PermissionRow.key)))

    assert {"users.view", "users.manage", "roles.manage"} <= keys


def test_first_sync_adds_rows_and_grants_default_roles(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW, MANAGE))

    assert set(db.scalars(select(PermissionRow.key))) == {"proxies.view", "proxies.manage"}
    assert member_keys(db) == {"proxies.view"}
    assert role(db, "admin").permissions == []  # admin holds everything implicitly


def test_a_permission_the_admin_removed_is_not_granted_again(db: Session) -> None:
    reg = registry_with(VIEW, MANAGE)
    sync_permissions(db, reg)
    member = role(db, "member")  # keep a reference: the collection event needs its parent
    member.permissions.clear()
    db.commit()

    sync_permissions(db, reg)

    assert member_keys(db) == set()


def test_permissions_removed_from_code_disappear_from_roles(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW, MANAGE))

    sync_permissions(db, registry_with(MANAGE))

    assert set(db.scalars(select(PermissionRow.key))) == {"proxies.manage"}
    assert member_keys(db) == set()


def test_label_changes_in_code_are_applied(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW))

    sync_permissions(
        db, registry_with(Permission("proxies.view", "Xem danh sách proxy", group="Proxy"))
    )

    assert db.get(PermissionRow, "proxies.view").label == "Xem danh sách proxy"  # type: ignore[union-attr]


def test_effective_permissions(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW, MANAGE))
    member_role, admin_role = role(db, "member"), role(db, "admin")
    manage = db.get(PermissionRow, "proxies.manage")
    extra = Role(key="proxy_admin", name="Quản lý proxy", permissions=[manage])
    member = User(email="m@example.com", name="M", password_hash="x", roles=[member_role])
    both = User(email="b@example.com", name="B", password_hash="x", roles=[member_role, extra])
    admin = User(email="a@example.com", name="A", password_hash="x", roles=[admin_role])
    db.add_all([extra, member, both, admin])
    db.commit()

    assert effective_permissions(member) == {"proxies.view"}
    assert effective_permissions(both) == {"proxies.view", "proxies.manage"}
    assert effective_permissions(admin) is ALL
