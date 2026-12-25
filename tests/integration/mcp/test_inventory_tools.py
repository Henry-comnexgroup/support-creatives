"""Look-up tools: profiles, proxies, Gmail accounts, XPaths."""

from fastapi import FastAPI

from tests.integration.gmail_accounts.conftest import add_account
from tests.integration.mcp.conftest import TokenFor
from tests.integration.profiles.conftest import add_gmail, add_profile, link
from tests.integration.profiles.conftest import add_proxy as add_proxy_row
from tests.integration.xpaths.conftest import add_xpath
from tests.support.mcp_client import McpTestClient, error_text


def test_list_profiles(app: FastAPI, token_for: TokenFor) -> None:
    with app.state.sessionmaker() as db:
        proxy = add_proxy_row(db, "10.0.0.9", name="US 1", status="ok", country_code="US")
        account = add_gmail(db, "a@gmail.com")
        first = add_profile(db, "Máy A", proxy_id=proxy.id, notes="máy chính")
        add_profile(db, "Máy B", os="macos")
        link(db, first, account)
    _, token = token_for("profiles.view")
    with McpTestClient(app, token) as mcp:
        everything = mcp.data("list_profiles")
        macs = mcp.data("list_profiles", {"os": "macos"})
        with_proxy = mcp.data("list_profiles", {"proxy": "has"})
    assert [p["name"] for p in everything["profiles"]] == ["Máy B", "Máy A"]
    assert [p["name"] for p in macs["profiles"]] == ["Máy B"]
    shown = with_proxy["profiles"][0]
    assert shown["name"] == "Máy A"
    assert shown["notes"] == "máy chính"
    assert shown["gmail_emails"] == ["a@gmail.com"]
    assert shown["proxy"] == {
        "id": proxy.id,
        "name": "US 1",
        "status": "ok",
        "exit_ip": None,
        "country": "US",
    }
    assert shown["browser"] == "closed"
    assert "fingerprint" not in shown and "user_agent" not in shown and "data_key" not in shown


def test_list_proxies(app: FastAPI, token_for: TokenFor) -> None:
    from tests.integration.proxies.conftest import add_proxy

    used = add_proxy(app, "10.0.0.1", 8080, username="khach", password="bi-mat")
    add_proxy(app, "10.0.0.2", 1080, scheme="socks5")
    with app.state.sessionmaker() as db:
        add_profile(db, "Máy A", proxy_id=used)
    _, token = token_for("proxies.view")
    with McpTestClient(app, token) as mcp:
        everything = mcp.data("list_proxies")
        found = mcp.data("list_proxies", {"query": "10.0.0.1"})
    assert everything["total"] == 2
    row = found["proxies"][0]
    assert row["host"] == "10.0.0.1" and row["port"] == 8080
    assert row["name"] == "10.0.0.1:8080"
    assert row["profiles"] == 1
    assert row["status"] == "unchecked"
    assert "username" not in row and "password" not in str(row)


def test_list_gmail_accounts(app: FastAPI, token_for: TokenFor) -> None:
    held = add_account(app, "giu@gmail.com", totp_secret="JBSWY3DPEHPK3PXP", status="active")
    add_account(app, "tu-do@gmail.com")
    with app.state.sessionmaker() as db:
        from app.modules.gmail_accounts.models import GmailAccount

        profile = add_profile(db, "Máy A")
        account = db.get(GmailAccount, held)
        assert account is not None
        link(db, profile, account)
    _, token = token_for("gmail.view")
    with McpTestClient(app, token) as mcp:
        everything = mcp.data("list_gmail_accounts")
        active = mcp.data("list_gmail_accounts", {"status": "active"})
    assert {a["email"] for a in everything["accounts"]} == {"giu@gmail.com", "tu-do@gmail.com"}
    assert active["accounts"] == [
        {
            "id": held,
            "email": "giu@gmail.com",
            "status": "active",
            "status_label": "Đang dùng",
            "profile": "Máy A",
            "has_2fa": True,
            "created_at": active["accounts"][0]["created_at"],
        }
    ]


def test_xpaths(app: FastAPI, token_for: TokenFor) -> None:
    admin, _ = token_for(admin=True)
    add_xpath(app, admin, "gmail.o_email", "//input[@type='email']", "Ô email")
    add_xpath(app, admin, "muse.nut_gui", "//button[1]", "Nút gửi")
    _, viewer = token_for("xpaths.view")
    with McpTestClient(app, viewer) as mcp:
        one = mcp.data("get_xpath", {"code": "gmail.o_email"})
        missing = mcp.call("get_xpath", {"code": "gmail.khong_co"})
        group = mcp.data("list_xpaths", {"group": "muse"})
    assert one["value"] == "//input[@type='email']"
    assert one["group"] == "gmail" and one["description"] == "Ô email"
    assert missing.is_error and "Không có XPath nào mã: gmail.khong_co" in error_text(missing)
    assert [x["code"] for x in group["xpaths"]] == ["muse.nut_gui"]


def test_each_look_up_needs_its_view_permission(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("chat.use")
    with McpTestClient(app, token) as mcp:
        tools = mcp.tools()
    hidden = {"list_profiles", "list_proxies", "list_gmail_accounts", "get_xpath", "list_xpaths"}
    assert not hidden & set(tools)
    assert "browser_status" not in tools
