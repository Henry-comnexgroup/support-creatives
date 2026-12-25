"""Look-up tools: profiles, proxies, Gmail accounts, XPaths. Read only, and never a secret:
no fingerprint, no proxy login, no Gmail password, 2FA key, backup or recovery data."""

from typing import Any

from app.modules.gmail_accounts import service as gmail_service
from app.modules.gmail_accounts.permissions import GMAIL_VIEW
from app.modules.mcp import shapes
from app.modules.mcp.registry import McpToolError, ToolEnv, mcp_tool
from app.modules.profiles import service as profile_service
from app.modules.profiles.permissions import PROFILES_VIEW
from app.modules.proxies import service as proxy_service
from app.modules.proxies.permissions import PROXIES_VIEW
from app.modules.xpaths import service as xpath_service
from app.modules.xpaths.permissions import XPATHS_VIEW


def _paged(page: Any, items: list[dict[str, Any]], key: str) -> dict[str, Any]:
    return {
        key: items,
        "page": page.number,
        "pages": page.pages,
        "total": page.total,
        "has_more": page.number < page.pages,
    }


@mcp_tool(PROFILES_VIEW, read_only=True)
def list_profiles(
    env: ToolEnv, query: str = "", os: str = "", proxy: str = "", page: int = 1
) -> dict[str, Any]:
    """Các profile trình duyệt (mỗi profile là một "máy"), mới nhất trước, 50 một trang.

    query: tìm theo tên. os: "windows", "macos", "linux". proxy: "has" (có proxy), "none" (không),
    "error" (proxy đang lỗi). Mỗi profile có proxy, email các Gmail, trạng thái trình duyệt
    (closed, starting, running, stopping, failed) và ghi chú."""
    filters = profile_service.ProfileFilter(q=query.strip(), os=os, proxy=proxy)
    found = profile_service.list_profiles(env.session, filters, max(1, page))
    runtime = getattr(env.app.state, "browser_runtime", None)  # never start it just to look
    items = [
        shapes.profile(row, runtime.status(row.profile.id) if runtime else None)
        for row in found.items
    ]
    return _paged(found, items, "profiles")


@mcp_tool(PROXIES_VIEW, read_only=True)
def list_proxies(
    env: ToolEnv, query: str = "", status: str = "", country: str = "", page: int = 1
) -> dict[str, Any]:
    """Các proxy trong kho, 50 một trang. query: tìm theo tên, host, IP ra. status: "ok",
    "error", "unchecked". country: mã quốc gia như "US", "VN". Không có tên đăng nhập, mật khẩu."""
    filters = proxy_service.ProxyFilter(q=query.strip(), status=status, country=country.upper())
    found = proxy_service.list_proxies(env.session, filters, max(1, page))
    db = env.session
    items = [shapes.proxy(row, proxy_service.usage_count(db, row.id)) for row in found.items]
    return _paged(found, items, "proxies")


@mcp_tool(GMAIL_VIEW, read_only=True)
def list_gmail_accounts(
    env: ToolEnv, query: str = "", status: str = "", page: int = 1
) -> dict[str, Any]:
    """Các tài khoản Gmail trong kho, 50 một trang: email, trạng thái (new: chưa dùng, active:
    đang dùng, verify: cần xác minh, disabled: bị khóa), profile đang giữ, có 2FA không.
    Không bao giờ có mật khẩu, khóa 2FA, mã dự phòng hay thông tin khôi phục."""
    filters = gmail_service.GmailFilter(q=query.strip(), status=status)
    found = gmail_service.list_accounts(env.session, filters, max(1, page))
    holders = profile_service.gmail_profiles(env.session, [a.id for a in found.items])
    items = [
        shapes.gmail(account, holders[account.id].name if account.id in holders else None)
        for account in found.items
    ]
    return _paged(found, items, "accounts")


@mcp_tool(XPATHS_VIEW, read_only=True)
def get_xpath(env: ToolEnv, code: str) -> dict[str, Any]:
    """Giá trị hiện tại của một XPath theo mã định danh (ví dụ "gmail.o_nhap_email")."""
    found = xpath_service.find_by_code(env.session, code.strip())
    if found is None:
        raise McpToolError(str(xpath_service.XPathNotFound([code.strip()])))
    return shapes.xpath(found)


@mcp_tool(XPATHS_VIEW, read_only=True)
def list_xpaths(env: ToolEnv, group: str = "", query: str = "", page: int = 1) -> dict[str, Any]:
    """Kho XPath, xếp theo mã, 50 một trang. group: đoạn đầu của mã (ví dụ "gmail");
    query: tìm theo mã, mô tả."""
    filters = xpath_service.XPathFilter(q=query.strip(), group=group.strip())
    found = xpath_service.list_xpaths(env.session, filters, max(1, page))
    return _paged(found, [shapes.xpath(row) for row in found.items], "xpaths")
