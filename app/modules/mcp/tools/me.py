"""whoami: who Claude works as, and what it may do."""

from typing import Any

from app import __version__
from app.modules.identity.models import User
from app.modules.identity.permissions import registry as permission_registry
from app.modules.mcp.permissions import MCP_USE
from app.modules.mcp.registry import TOOLS, ToolEnv, mcp_tool, visible_names


@mcp_tool(MCP_USE, read_only=True)
def whoami(env: ToolEnv) -> dict[str, Any]:
    """Cho biết bạn đang làm việc với tư cách ai trong support-creatives: tên, email, nhóm
    quyền, các quyền đang có, phiên bản app và các tool gọi được.

    Gọi đầu tiên khi chưa rõ mình làm được gì."""
    user = env.session.get(User, env.user.id) or env.user
    return {
        "name": user.name,
        "email": user.email,
        "roles": [role.name for role in user.roles],
        "permissions": sorted(p.key for p in permission_registry if p.key in env.permissions),
        "app_version": __version__,
        "tools": sorted(visible_names(TOOLS, env.permissions)),
    }
