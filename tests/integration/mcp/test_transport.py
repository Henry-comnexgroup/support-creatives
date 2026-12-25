"""/mcp over HTTP: the token gate, Origin, hosts, the tool wrapper, hidden tools, whoami."""

import logging
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import __version__
from app.modules.mcp import server as mcp_server
from app.modules.mcp.registry import McpToolError, ToolEnv, ToolSpec
from tests.integration.mcp.conftest import TokenFor
from tests.support.mcp_client import McpTestClient, error_text

RPC = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
ACCEPT = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def test_whoami_answers_as_the_tokens_owner(app: FastAPI, token_for: TokenFor) -> None:
    user, token = token_for("chat.use", "media.view")
    with McpTestClient(app, token) as mcp:
        me = mcp.data("whoami")
    assert me["email"] == user.email
    assert me["name"] == user.name
    assert me["permissions"] == ["chat.use", "mcp.use", "media.view"]
    assert me["app_version"] == __version__
    assert "whoami" in me["tools"]


def test_an_admin_holds_every_permission(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for(admin=True)
    with McpTestClient(app, token) as mcp:
        me = mcp.data("whoami")
    assert {"mcp.use", "users.manage", "gmail.reveal"} <= set(me["permissions"])
    assert me["roles"] == ["Quản trị viên"]


def test_a_lan_address_works_too(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for()
    with McpTestClient(app, token, base_url="http://192.168.1.20:8000") as mcp:
        assert mcp.data("whoami")["permissions"] == ["mcp.use"]


def test_the_server_names_itself(app: FastAPI) -> None:
    server = app.state.mcp_server
    assert server.name == "support-creatives"
    assert server.version == __version__


def test_mcp_answers_at_exactly_mcp_without_a_redirect(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for()
    with TestClient(app) as client:
        response = client.post(
            "/mcp", json=RPC, headers={**ACCEPT, "Authorization": f"Bearer {token}"}
        )
    assert response.status_code == 200
    assert response.json()["result"]["tools"][0]["name"] == "whoami"


def test_a_request_with_an_origin_is_refused(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for()
    headers = {**ACCEPT, "Authorization": f"Bearer {token}", "Origin": "http://evil.example"}
    with TestClient(app) as client:
        response = client.post("/mcp", json=RPC, headers=headers)
    assert response.status_code == 403


def test_unknown_pages_still_get_the_apps_404(app: FastAPI) -> None:
    with TestClient(app) as client:
        response = client.get("/khong-co", headers={"Accept": "application/json"})
    assert response.status_code in (401, 404)  # anonymous: the login gate answers first
    assert "mcp" not in response.text.lower()


# ---------- the wrapper, with tools made for these tests ----------


def _ok(env: ToolEnv, word: str, times: int = 1) -> dict[str, object]:
    """Lặp lại một từ."""
    return {"said": " ".join([word] * times), "by": env.user.email, "db": env.db is not None}


def _refused(env: ToolEnv) -> dict[str, object]:
    """Luôn từ chối."""
    raise McpToolError("Không tìm thấy hội thoại.")


def _broken(env: ToolEnv) -> dict[str, object]:
    """Luôn hỏng."""
    raise RuntimeError("boom: internal detail")


def _gmail_only(env: ToolEnv) -> dict[str, object]:
    """Chỉ ai có gmail.view."""
    return {"ok": True}


async def _later(env: ToolEnv, n: int) -> dict[str, object]:
    """Tool async."""
    return {"n": n + 1, "user": env.user.id}


TEST_TOOLS = [
    ToolSpec(_ok, "mcp.use", read_only=True, name="say"),
    ToolSpec(_refused, "mcp.use", name="refuse"),
    ToolSpec(_broken, "mcp.use", name="break_down"),
    ToolSpec(_gmail_only, "gmail.view", read_only=True, name="gmail_only"),
    ToolSpec(_later, "mcp.use", open_world=True, name="later"),
]


@pytest.fixture
def test_server(app: FastAPI) -> Iterator[None]:
    mcp_server.install(app, mcp_server.build_server(app, TEST_TOOLS))
    yield


def test_a_tool_gets_its_arguments_the_user_and_a_db_session(
    app: FastAPI, test_server: None, token_for: TokenFor
) -> None:
    user, token = token_for()
    with McpTestClient(app, token) as mcp:
        assert mcp.data("say", {"word": "chào", "times": 2}) == {
            "said": "chào chào",
            "by": user.email,
            "db": True,
        }
        assert mcp.data("later", {"n": 41}) == {"n": 42, "user": user.id}


def test_the_schema_hides_env_and_ctx(app: FastAPI, test_server: None) -> None:
    say = app.state.mcp_server._tool_manager.get_tool("say")
    assert say.parameters["properties"].keys() == {"word", "times"}
    assert say.parameters["required"] == ["word"]
    assert say.description == "Lặp lại một từ."
    assert say.annotations.read_only_hint is True
    assert app.state.mcp_server._tool_manager.get_tool("later").annotations.open_world_hint


def test_a_business_error_comes_back_as_a_tool_error_with_its_message(
    app: FastAPI, test_server: None, token_for: TokenFor
) -> None:
    _, token = token_for()
    with McpTestClient(app, token) as mcp:
        result = mcp.call("refuse")
    assert result.is_error
    assert "Không tìm thấy hội thoại." in error_text(result)


def test_an_unexpected_error_is_logged_and_hidden(
    app: FastAPI, test_server: None, token_for: TokenFor, caplog: pytest.LogCaptureFixture
) -> None:
    _, token = token_for()
    with caplog.at_level(logging.INFO), McpTestClient(app, token) as mcp:
        result = mcp.call("break_down")
    assert result.is_error
    assert "Lỗi máy chủ, xem log của app." in error_text(result)
    assert "boom" not in error_text(result)
    assert "boom: internal detail" in caplog.text


def test_each_call_logs_one_line_without_arguments(
    app: FastAPI, test_server: None, token_for: TokenFor, caplog: pytest.LogCaptureFixture
) -> None:
    user, token = token_for()
    with caplog.at_level(logging.INFO, logger="app.modules.mcp"), McpTestClient(app, token) as mcp:
        mcp.call("say", {"word": "bí-mật-123"})
    lines = [r.getMessage() for r in caplog.records if r.name.startswith("app.modules.mcp")]
    assert any(f"tool=say user={user.id}" in line and line.endswith("ok") for line in lines)
    assert "bí-mật-123" not in caplog.text
    assert token not in caplog.text


def test_tools_list_hides_what_the_user_cannot_call(
    app: FastAPI, test_server: None, token_for: TokenFor
) -> None:
    _, plain = token_for()
    _, gmail = token_for("gmail.view")
    with McpTestClient(app, plain) as mcp:
        assert mcp.tools() == ["break_down", "later", "refuse", "say"]
        assert mcp.tools(token=gmail) == ["break_down", "gmail_only", "later", "refuse", "say"]
        hidden = mcp.call("gmail_only")
    assert hidden.is_error
    assert "Bạn không có quyền dùng tool này." in error_text(hidden)


def test_claude_gets_the_instructions_at_initialize(app: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for()
    with McpTestClient(app, token) as mcp:
        text = mcp.instructions()
    assert text is not None
    assert text.startswith("support-creatives là công cụ nội bộ")
    assert "wait_for_messages(" in text
