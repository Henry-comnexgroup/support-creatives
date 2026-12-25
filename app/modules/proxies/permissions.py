"""Permissions of the proxies module. Nobody holds them by default since D27 (members had
both, D15)."""

from app.modules.identity.permissions import Permission, registry

PROXIES_VIEW = registry.declare(Permission("proxies.view", "Xem danh sách proxy", group="Proxy"))
PROXIES_MANAGE = registry.declare(
    Permission(
        "proxies.manage",
        "Thêm, sửa, xóa, nhập, kiểm tra proxy và xem mật khẩu proxy",
        group="Proxy",
    )
)
