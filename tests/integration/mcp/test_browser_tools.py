"""Browser tools: open and close as the /profiles buttons do, with the tests' fake launcher."""

import pytest
from fastapi import FastAPI

from app.modules.browser_runtime import service as runtime_service
from tests.integration.browser_runtime.conftest import launcher as launcher
from tests.integration.browser_runtime.conftest import runtime_app as runtime_app
from tests.integration.browser_runtime.conftest import wait_until
from tests.integration.mcp.conftest import TokenFor
from tests.integration.profiles.conftest import add_profile
from tests.integration.proxies.conftest import ip_url as ip_url
from tests.support.mcp_client import McpTestClient, error_text


@pytest.fixture
def ready(runtime_app: FastAPI, ip_url: str) -> FastAPI:
    runtime_app.state.settings = runtime_app.state.settings.model_copy(
        update={"proxy_check_url": f"{ip_url}/ip", "proxy_check_timeout": 3}
    )
    return runtime_app


def test_open_status_and_close(ready: FastAPI, token_for: TokenFor) -> None:
    with ready.state.sessionmaker() as db:
        profile_id = add_profile(db, "Máy A").id
    _, token = token_for("browser.run")
    with McpTestClient(ready, token) as mcp:
        before = mcp.data("browser_status", {"profile_ids": [profile_id]})
        opened = mcp.data("open_browser", {"profile_id": profile_id})
        wait_until(lambda: runtime_service.runtime_of(ready).status(profile_id).state == "running")
        running = mcp.data("browser_status")
        again = mcp.data("open_browser", {"profile_id": profile_id})
        closed = mcp.data("close_browser", {"profile_id": profile_id})
        wait_until(lambda: runtime_service.runtime_of(ready).status(profile_id) is None)
        idle = mcp.data("close_browser", {"profile_id": profile_id})

    assert before["browsers"] == [
        {"profile_id": profile_id, "state": "closed", "reason": None, "since": None}
    ]
    assert opened["queued"] is True and opened["message"] == "Đang mở trình duyệt."
    assert [(b["profile_id"], b["state"]) for b in running["browsers"]] == [(profile_id, "running")]
    assert again["queued"] is False and again["message"] == "Profile đang mở."
    assert closed["stopping"] is True
    assert idle["stopping"] is False and idle["message"] == "Trình duyệt không chạy."


def test_an_unknown_profile(ready: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("browser.run")
    with McpTestClient(ready, token) as mcp:
        result = mcp.call("open_browser", {"profile_id": 999})
    assert result.is_error and "Không tìm thấy profile." in error_text(result)


def test_browser_tools_need_browser_run(ready: FastAPI, token_for: TokenFor) -> None:
    _, token = token_for("profiles.view")
    with McpTestClient(ready, token) as mcp:
        tools = mcp.tools()
    assert not {"browser_status", "open_browser", "close_browser"} & set(tools)
