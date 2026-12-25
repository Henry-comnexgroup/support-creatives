"""Permissions of the chat module (members get it by default, D22)."""

from app.modules.identity.permissions import Permission, registry

CHAT_USE = registry.declare(
    Permission(
        "chat.use",
        "Dùng chat: tạo, đổi tên hội thoại của mình và gửi tin",
        group="Chat",
        default_roles=("member",),
    )
)
