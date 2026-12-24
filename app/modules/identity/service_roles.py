"""Roles and permissions: syncing the catalogue, computing what a user may do, editing roles."""

import re
from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission as PermissionRow
from app.modules.identity.models import Role, User, user_roles
from app.modules.identity.permissions import ALL, PermissionRegistry, registry
from app.text import search_key


def sync_permissions(db: Session, catalogue: PermissionRegistry = registry) -> None:
    """Make the permissions table match the code.

    New keys are added and granted to their default roles once; keys gone from the code are
    deleted (the database drops them from every role). Labels follow the code.
    """
    declared = {perm.key: perm for perm in catalogue}
    existing = {row.key: row for row in db.scalars(select(PermissionRow))}
    roles = {role.key: role for role in db.scalars(select(Role))}

    for key, perm in declared.items():
        row = existing.get(key)
        if row is None:
            row = PermissionRow(key=key, label=perm.label, group_label=perm.group)
            row.description = perm.description
            db.add(row)
            for role_key in perm.default_roles:
                role = roles.get(role_key)
                if role is not None and not role.is_system:
                    role.permissions.append(row)
        else:
            row.label, row.group_label, row.description = perm.label, perm.group, perm.description

    for key, row in existing.items():
        if key not in declared:
            db.delete(row)
    db.commit()
    db.expire_all()


def effective_permissions(user: User) -> frozenset[str]:
    if any(role.is_system for role in user.roles):
        return ALL
    return frozenset(perm.key for role in user.roles for perm in role.permissions)


ADMIN_READ_ONLY = "Nhóm Quản trị viên luôn có toàn quyền và không sửa được."


class RoleFormError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__(", ".join(errors))
        self.errors = errors


class RoleActionError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


@dataclass(slots=True)
class RoleForm:
    name: str = ""
    description: str = ""
    permissions: list[str] = field(default_factory=list)

    @classmethod
    def of(cls, role: Role) -> "RoleForm":
        return cls(role.name, role.description, [perm.key for perm in role.permissions])


def user_count(db: Session, role: Role) -> int:
    return (
        db.scalar(
            select(func.count()).select_from(user_roles).where(user_roles.c.role_id == role.id)
        )
        or 0
    )


def roles_with_counts(db: Session) -> list[tuple[Role, int]]:
    return [(role, user_count(db, role)) for role in db.scalars(select(Role).order_by(Role.id))]


def permission_groups(db: Session) -> list[tuple[str, list[PermissionRow]]]:
    groups: dict[str, list[PermissionRow]] = {}
    for row in db.scalars(
        select(PermissionRow).order_by(PermissionRow.group_label, PermissionRow.key)
    ):
        groups.setdefault(row.group_label, []).append(row)
    return list(groups.items())


def _make_key(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "_", search_key(name)).strip("_")[:40] or "nhom"
    key, n = base, 2
    while db.scalar(select(Role.id).where(Role.key == key)) is not None:
        key, n = f"{base}_{n}", n + 1
    return key


def _clean(
    db: Session, form: RoleForm, *, role_id: int | None = None
) -> tuple[str, str, list[PermissionRow]]:
    errors: dict[str, str] = {}
    name = " ".join(form.name.split())
    description = form.description.strip()
    if not name:
        errors["name"] = "Tên nhóm không được để trống."
    elif len(name) > 100:
        errors["name"] = "Tên nhóm tối đa 100 ký tự."
    elif (
        db.scalar(
            select(Role.id).where(
                func.sc_search_key(Role.name) == search_key(name), Role.id != role_id
            )
        )
        is not None
    ):
        errors["name"] = "Đã có nhóm tên này."
    if len(description) > 255:
        errors["description"] = "Mô tả tối đa 255 ký tự."
    if errors:
        raise RoleFormError(errors)
    perms = list(db.scalars(select(PermissionRow).where(PermissionRow.key.in_(form.permissions))))
    return name, description, perms


def create_role(db: Session, form: RoleForm) -> Role:
    name, description, perms = _clean(db, form)
    role = Role(key=_make_key(db, name), name=name, description=description, permissions=perms)
    db.add(role)
    db.commit()
    return role


def update_role(db: Session, role: Role, form: RoleForm) -> None:
    if role.is_system:
        raise RoleActionError(ADMIN_READ_ONLY)
    role.name, role.description, role.permissions = _clean(db, form, role_id=role.id)
    db.commit()


def delete_role(db: Session, role: Role) -> None:
    if role.is_system:
        raise RoleActionError("Không xóa được nhóm Quản trị viên.")
    if role.key == "member":
        raise RoleActionError(
            "Không xóa được nhóm Thành viên: đây là nhóm mặc định cho tài khoản mới."
        )
    holders = user_count(db, role)
    if holders:
        raise RoleActionError(
            f"Nhóm {role.name} còn {holders} người dùng. Bỏ nhóm này khỏi họ trước khi xóa."
        )
    db.delete(role)
    db.commit()
