"""The instructions Claude gets at initialize: short, and every tool call in them is a real tool."""

import re

import app.modules.mcp.tools.browser
import app.modules.mcp.tools.chat
import app.modules.mcp.tools.inventory
import app.modules.mcp.tools.me
import app.modules.mcp.tools.media
import app.modules.mcp.tools.muse  # noqa: F401 - registers every tool group
from app.modules.mcp.instructions import INSTRUCTIONS
from app.modules.mcp.registry import TOOLS


def test_every_tool_call_in_the_instructions_names_a_registered_tool() -> None:
    called = set(re.findall(r"\b([a-z]+(?:_[a-z]+)*)\(", INSTRUCTIONS))
    names = {spec.tool_name for spec in TOOLS}
    assert called, "the instructions name no tool"
    assert called <= names, called - names
    assert {"create_upload_link", "generate_video", "wait_for_messages"} <= called


def test_the_instructions_stay_short() -> None:
    assert len(INSTRUCTIONS) <= 2000


def test_the_full_tool_set_of_the_spec_is_registered() -> None:
    assert {spec.tool_name for spec in TOOLS} == {
        "whoami",
        "search_media",
        "list_media_types",
        "get_media",
        "create_upload_link",
        "get_download_link",
        "list_conversations",
        "create_conversation",
        "get_messages",
        "send_message",
        "wait_for_messages",
        "list_profiles",
        "list_proxies",
        "list_gmail_accounts",
        "get_xpath",
        "list_xpaths",
        "browser_status",
        "open_browser",
        "close_browser",
        "list_muse_gmails",
        "set_conversation_muse",
        "generate_video",
        "retry_message",
    }
