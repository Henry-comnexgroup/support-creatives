"""Permissions of the sniffing module. Nobody holds them by default: admins hold every permission.

The files hold cookies and tokens of the recorded sessions, so `member` does not get them.
"""

from app.modules.identity.permissions import Permission, registry

SNIFFING_RUN = registry.declare(
    Permission(
        "sniffing.run", "Bắt đầu, dừng sniff request/response của trình duyệt", group="Sniffing"
    )
)
SNIFFING_DOWNLOAD = registry.declare(
    Permission("sniffing.download", "Xem, tải và xóa file sniff", group="Sniffing")
)
