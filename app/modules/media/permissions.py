"""Permissions of the media module (members get both by default, D21)."""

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
