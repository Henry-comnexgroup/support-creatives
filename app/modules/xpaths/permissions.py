"""Permissions of the xpaths module. Nobody holds them by default: admins hold every permission."""

from app.modules.identity.permissions import Permission, registry

XPATHS_VIEW = registry.declare(
    Permission("xpaths.view", "Xem danh sách XPath và lịch sử đổi giá trị", group="XPath")
)
XPATHS_MANAGE = registry.declare(
    Permission(
        "xpaths.manage",
        "Thêm, sửa, xóa XPath và quay lại giá trị cũ",
        group="XPath",
    )
)
