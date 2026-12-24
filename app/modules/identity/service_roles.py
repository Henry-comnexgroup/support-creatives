"""Roles and permissions: syncing the catalogue, computing what a user may do."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.identity.models import Permission as PermissionRow
from app.modules.identity.models import Role, User
from app.modules.identity.permissions import ALL, PermissionRegistry, registry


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
