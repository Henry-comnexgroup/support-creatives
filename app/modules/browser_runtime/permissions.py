"""Permissions of the browser_runtime module. Nobody holds it by default since D27 (members had it,
D19)."""

from app.modules.identity.permissions import Permission, registry

BROWSER_RUN = registry.declare(
    Permission(
        "browser.run",
        "Mở, tắt trình duyệt của profile và xem màn hình",
        group="Trình duyệt",
    )
)
