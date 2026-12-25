"""SPEC-mcp success criteria against the bench: a token made on /account, the official MCP client at
/mcp, a file uploaded through a link, a message that shows on /chat, and the token revoked.

Runs as the bench admin. The conversation (e2e-mcp-<tag>) and the token are removed at the end.
"""

import os
import re
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import anyio
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from playwright.sync_api import Page, expect

FIXTURES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "media"
COMMAND = re.compile(r'--header "Authorization: Bearer (scm_[\w-]+)"')


def _call(base_url: str, token: str, tool: str, arguments: dict[str, Any] | None = None) -> Any:
    async def run() -> Any:
        headers = {"Authorization": f"Bearer {token}"}
        async with httpx2.AsyncClient(headers=headers, timeout=60) as http:
            url = f"{base_url}/mcp"
            async with Client(streamable_http_client(url, http_client=http)) as client:
                result = await client.call_tool(tool, arguments or {})
        assert not result.is_error, result.content
        return result.structured_content

    # Playwright's sync API keeps an asyncio loop on this thread: run the client on another one.
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(anyio.run, run).result()


def _make_token(page: Page, base_url: str, label: str) -> str:
    page.goto(f"{base_url}/account")
    page.locator("#mcp-tokens #f-label").fill(label)
    page.locator("#mcp-tokens").get_by_role("button", name="Tạo token").click()
    command = page.locator("#mcp-command")
    expect(command).to_contain_text("claude mcp add --transport http support-creatives")
    match = COMMAND.search(command.inner_text())
    assert match is not None
    return match.group(1)


def _revoke(page: Page, base_url: str, label: str) -> None:
    page.goto(f"{base_url}/account")
    row = page.locator("#mcp-tokens tr[data-token-row]", has_text=label)
    row.get_by_role("button", name="Thu hồi").click()
    page.locator("#confirm-dialog").get_by_role("button", name="Thu hồi").click()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã thu hồi token")
    expect(page.locator("#mcp-tokens tr[data-token-row]", has_text=label)).to_have_count(0)


def test_claude_works_through_mcp_with_a_token_from_the_account_page(
    page: Page, base_url: str, tmp_path: Path
) -> None:
    tag = uuid.uuid4().hex[:8]
    label = f"e2e-mcp-{tag}"
    token = _make_token(page, base_url, label)
    assert token not in page.goto(f"{base_url}/account").text()  # type: ignore[union-attr]

    me = _call(base_url, token, "whoami")
    assert me["email"] == os.environ.get("SC_E2E_ADMIN_EMAIL", me["email"])
    assert "generate_video" in me["tools"]

    conversation = _call(base_url, token, "create_conversation", {"title": label})
    link = _call(base_url, token, "create_upload_link")
    photo = tmp_path / f"{label}.jpg"
    photo.write_bytes((FIXTURES / "photo.jpg").read_bytes() + os.urandom(16))
    with photo.open("rb") as stream:
        uploaded = httpx2.post(link["url"], files={"file": (photo.name, stream, "image/jpeg")})
    assert uploaded.status_code == 200, uploaded.text
    media_id = uploaded.json()["media_id"]

    text = f"{label} từ Claude"
    arguments = {"conversation_id": conversation["id"], "text": text, "media_ids": [media_id]}
    sent = _call(base_url, token, "send_message", arguments)
    assert sent["status"] == "saved"

    page.goto(f"{base_url}/chat/{conversation['id']}")
    message = page.locator(f"#msg-{sent['id']}")
    expect(message.locator(".bubble")).to_have_text(text)
    expect(message.locator(".msg-files")).to_be_visible()

    down = _call(base_url, token, "get_download_link", {"media_id": media_id})
    fetched = httpx2.get(down["url"])
    assert fetched.status_code == 200
    assert fetched.content == photo.read_bytes()

    page.get_by_role("button", name="Xóa hội thoại", exact=True).click()
    page.locator("#confirm-dialog").get_by_role("button", name="Xóa").click()
    expect(page.locator("#toasts .toast").last).to_contain_text("Đã xóa hội thoại")

    _revoke(page, base_url, label)
    refused = httpx2.post(
        f"{base_url}/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    assert refused.status_code == 401
