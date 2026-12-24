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


VIEW = Permission("demo.view", "Xem mục thử", group="Thử", default_roles=("member",))
MANAGE = Permission("demo.manage", "Sửa mục thử", group="Thử")


def role(db: Session, key: str) -> Role:
    return db.scalars(select(Role).where(Role.key == key)).one()


def member_keys(db: Session) -> set[str]:
    db.expire_all()
    return {p.key for p in role(db, "member").permissions if p.key.startswith("demo.")}


def test_startup_syncs_identity_permissions(app: FastAPI, db: Session) -> None:
    keys = set(db.scalars(select(PermissionRow.key)))

    assert {"users.view", "users.manage", "roles.manage"} <= keys


def test_first_sync_adds_rows_and_grants_default_roles(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW, MANAGE))

    assert {"demo.view", "demo.manage"} <= set(db.scalars(select(PermissionRow.key)))
    assert member_keys(db) == {"demo.view"}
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

    keys = set(db.scalars(select(PermissionRow.key)))
    assert "demo.manage" in keys and "demo.view" not in keys
    assert member_keys(db) == set()


def test_label_changes_in_code_are_applied(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW))

    sync_permissions(
        db, registry_with(Permission("demo.view", "Xem danh sách mục thử", group="Thử"))
    )

    assert db.get(PermissionRow, "demo.view").label == "Xem danh sách mục thử"  # type: ignore[union-attr]


def test_effective_permissions(db: Session) -> None:
    sync_permissions(db, registry_with(VIEW, MANAGE))
    member_role, admin_role = role(db, "member"), role(db, "admin")
    manage = db.get(PermissionRow, "demo.manage")
    extra = Role(key="demo_admin", name="Quản lý mục thử", permissions=[manage])
    member = User(email="m@example.com", name="M", password_hash="x", roles=[member_role])
    both = User(email="b@example.com", name="B", password_hash="x", roles=[member_role, extra])
    admin = User(email="a@example.com", name="A", password_hash="x", roles=[admin_role])
    db.add_all([extra, member, both, admin])
    db.commit()

    assert {k for k in effective_permissions(member) if k.startswith("demo.")} == {"demo.view"}
    assert {k for k in effective_permissions(both) if k.startswith("demo.")} == {
        "demo.view",
        "demo.manage",
    }
    assert effective_permissions(admin) is ALL
