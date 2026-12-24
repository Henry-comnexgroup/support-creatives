"""The permission catalogue. Every module declares its permissions here at import time.

    PROXIES_VIEW = registry.declare(Permission("proxies.view", "Xem proxy", group="Proxy"))

The catalogue is synced into the database on startup (service_roles.sync_permissions).
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass

KEY_FORMAT = re.compile(r"^[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*$")


@dataclass(frozen=True, slots=True)
class Permission:
    key: str
    label: str
    group: str
    description: str = ""
    default_roles: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not KEY_FORMAT.match(self.key):
            raise ValueError(f"Mã quyền không hợp lệ (cần dạng module.hanh_dong): {self.key!r}")


class PermissionRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Permission] = {}

    def declare(self, permission: Permission) -> str:
        if permission.key in self._items:
            raise ValueError(f"Quyền đã được khai báo: {permission.key}")
        self._items[permission.key] = permission
        return permission.key

    def __contains__(self, key: object) -> bool:
        return key in self._items

    def __iter__(self) -> Iterator[Permission]:
        return iter(sorted(self._items.values(), key=lambda p: (p.group, p.key)))


class _AllPermissions(frozenset[str]):
    """What the admin role holds: every key, including ones declared later."""

    def __contains__(self, key: object) -> bool:
        return True

    def __repr__(self) -> str:
        return "ALL"


ALL: frozenset[str] = _AllPermissions()

registry = PermissionRegistry()

USERS_VIEW = registry.declare(
    Permission("users.view", "Xem danh sách tài khoản", group="Tài khoản")
)
USERS_MANAGE = registry.declare(
    Permission("users.manage", "Tạo, sửa, khóa tài khoản, đặt lại mật khẩu", group="Tài khoản")
)
ROLES_MANAGE = registry.declare(
    Permission("roles.manage", "Tạo, sửa, xóa nhóm quyền", group="Nhóm quyền")
)
