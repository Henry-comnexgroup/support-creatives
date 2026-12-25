"""Browser tools: open and close a profile's browser as on /profiles, and read the states."""

from typing import Any

from app.modules.browser_runtime import service as runtime_service
from app.modules.browser_runtime.permissions import BROWSER_RUN
from app.modules.mcp import shapes
from app.modules.mcp.registry import McpToolError, ToolEnv, mcp_tool
from app.modules.profiles import service as profile_service

NO_PROFILE = "Không tìm thấy profile."


def _state(env: ToolEnv, profile_id: int) -> dict[str, Any]:
    runtime = getattr(env.app.state, "browser_runtime", None)  # never start it just to look
    run = runtime.status(profile_id) if runtime is not None else None
    return {
        "profile_id": profile_id,
        "state": run.state if run is not None else "closed",
        "reason": run.reason if run is not None else None,
        "since": shapes.local_iso(run.since) if run is not None else None,
    }


def _profile(env: ToolEnv, profile_id: int) -> Any:
    profile = profile_service.get_profile(env.session, profile_id)
    if profile is None:
        raise McpToolError(NO_PROFILE)
    return profile


@mcp_tool(BROWSER_RUN, read_only=True)
def browser_status(env: ToolEnv, profile_ids: list[int] | None = None) -> dict[str, Any]:
    """Trạng thái trình duyệt của các profile: closed (tắt), starting (đang mở), running (đang
    chạy), stopping (đang tắt), failed (không mở được, kèm lý do). Không truyền profile_ids thì trả
    các profile đang có trình duyệt."""
    runtime = getattr(env.app.state, "browser_runtime", None)
    if profile_ids is None:
        profile_ids = sorted(runtime.running_ids()) if runtime is not None else []
    return {"browsers": [_state(env, profile_id) for profile_id in profile_ids]}


@mcp_tool(BROWSER_RUN)
def open_browser(env: ToolEnv, profile_id: int) -> dict[str, Any]:
    """Mở trình duyệt của một profile, như nút Mở trên /profiles: kiểm proxy (lỗi thì không mở,
    không bao giờ dùng IP máy thay), kiểm tài nguyên, rồi mở ở nền. Theo dõi bằng browser_status."""
    profile = _profile(env, profile_id)
    queued = runtime_service.open_profile(env.app, profile.id, env.user.name)
    note = "Đang mở trình duyệt." if queued else "Profile đang mở."
    return _state(env, profile.id) | {"queued": queued, "message": note}


@mcp_tool(BROWSER_RUN)
def close_browser(env: ToolEnv, profile_id: int) -> dict[str, Any]:
    """Tắt trình duyệt của một profile, như nút Tắt trên /profiles."""
    profile = _profile(env, profile_id)
    stopping = runtime_service.close_profile(env.app, profile.id)
    note = "Đang tắt trình duyệt." if stopping else "Trình duyệt không chạy."
    return _state(env, profile.id) | {"stopping": stopping, "message": note}
