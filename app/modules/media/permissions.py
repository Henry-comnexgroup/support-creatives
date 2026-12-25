"""Permissions of the media module (members get all three by default, D24 and D31)."""

from app.modules.identity.permissions import Permission, registry

MEDIA_VIEW = registry.declare(
    Permission(
        "media.view",
        "Xem kho media, mở xem và tải ảnh/video về máy",
        group="Kho media",
        default_roles=("member",),
    )
)
MEDIA_UPLOAD = registry.declare(
    Permission(
        "media.upload",
        "Tải ảnh/video lên kho media",
        group="Kho media",
        default_roles=("member",),
    )
)
MEDIA_MANAGE = registry.declare(
    Permission(
        "media.manage",
        "Đổi tên tệp, gắn loại cho tệp, thêm/sửa/xóa loại trong kho media",
        group="Kho media",
        default_roles=("member",),
    )
)
