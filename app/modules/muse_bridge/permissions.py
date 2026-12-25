"""Permission of muse-bridge (SPEC-muse-bridge.md); members get it by default (beyond D27)."""

from app.modules.identity.permissions import Permission, registry

MUSE_USE = registry.declare(
    Permission(
        "muse.use",
        "Chọn Gmail Muse cho hội thoại của mình, gửi tin sang Muse để tạo video, bấm Gửi lại",
        group="Chat",
        default_roles=("member",),
    )
)
