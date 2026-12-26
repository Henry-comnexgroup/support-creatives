"""Permissions of the proxies module (members get both by default, D15)."""

from app.modules.identity.permissions import Permission, registry

PROXIES_VIEW = registry.declare(
    Permission("proxies.view", "Xem danh sách proxy", group="Proxy", default_roles=("member",))
)
PROXIES_MANAGE = registry.declare(
    Permission(
        "proxies.manage",
        "Thêm, sửa, xóa, nhập, kiểm tra proxy và xem mật khẩu proxy",
        group="Proxy",
        default_roles=("member",),
    )
)
