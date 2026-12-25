"""Permissions of the gmail-accounts module. Nobody holds them by default since D27 (members had all
three, D16)."""

from app.modules.identity.permissions import Permission, registry

GMAIL_VIEW = registry.declare(
    Permission(
        "gmail.view",
        "Xem danh sách tài khoản Gmail (không thấy mật khẩu)",
        group="Gmail",
    )
)
GMAIL_MANAGE = registry.declare(
    Permission(
        "gmail.manage",
        "Thêm, sửa, xóa, nhập và đổi trạng thái tài khoản Gmail",
        group="Gmail",
    )
)
GMAIL_REVEAL = registry.declare(
    Permission(
        "gmail.reveal",
        "Xem mật khẩu, mã 2FA và mã dự phòng của tài khoản Gmail",
        group="Gmail",
    )
)
