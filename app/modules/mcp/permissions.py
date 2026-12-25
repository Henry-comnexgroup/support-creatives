"""Permission of mcp (SPEC-mcp.md, D33): admins only by default."""

from app.modules.identity.permissions import Permission, registry

MCP_USE = registry.declare(
    Permission(
        "mcp.use",
        "Tạo token và cho Claude dùng app qua MCP, trong phạm vi quyền của chính mình",
        group="Claude (MCP)",
    )
)
