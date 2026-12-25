"""Permissions of the profiles module. Nobody holds them by default since D27 (members had
both, D18)."""

from app.modules.identity.permissions import Permission, registry

PROFILES_VIEW = registry.declare(
    Permission(
        "profiles.view",
        "Xem danh sách profile và tóm tắt fingerprint",
        group="Profile",
    )
)
PROFILES_MANAGE = registry.declare(
    Permission(
        "profiles.manage",
        "Thêm, sửa, xóa, nhân bản profile, gán proxy và Gmail, tạo lại fingerprint",
        group="Profile",
    )
)
