"""Permissions of the browser_runtime module (members have it by default)."""

from app.modules.identity.permissions import Permission, registry

BROWSER_RUN = registry.declare(
    Permission(
        "browser.run",
        "Mở, tắt trình duyệt của profile và xem màn hình",
        group="Trình duyệt",
        default_roles=("member",),
    )
)
