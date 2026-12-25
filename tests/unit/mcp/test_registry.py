"""The tool registry: what a declared tool records, and which tools a user may see."""

import inspect

from mcp.server.mcpserver import Context

from app.modules.identity.permissions import ALL
from app.modules.mcp.registry import TOOLS, ToolEnv, ToolSpec, mcp_tool, visible_names


def test_mcp_tool_records_the_function_with_its_permission_and_hints() -> None:
    before = len(TOOLS)

    @mcp_tool("chat.use", read_only=True, name="tmp_probe")
    def probe(env: ToolEnv, x: int) -> dict[str, int]:
        """Thử."""
        return {"x": x}

    try:
        spec = TOOLS[-1]
        assert len(TOOLS) == before + 1
        assert spec.fn is probe
        assert spec.permission == "chat.use"
        assert spec.read_only and not spec.open_world
        assert spec.tool_name == "tmp_probe"
    finally:
        TOOLS.pop()


def test_the_tool_name_defaults_to_the_function_name() -> None:
    def list_things(env: ToolEnv) -> dict[str, int]:
        return {}

    assert ToolSpec(list_things, "mcp.use").tool_name == "list_things"


def test_the_public_signature_drops_env_and_adds_a_context() -> None:
    def tool(env: ToolEnv, a: int, b: str = "x") -> dict[str, int]:
        return {}

    signature = ToolSpec(tool, "mcp.use").public_signature()

    assert list(signature.parameters) == ["a", "b", "ctx"]
    assert signature.parameters["ctx"].annotation is Context
    assert signature.parameters["ctx"].kind is inspect.Parameter.KEYWORD_ONLY


def test_visible_names_follow_permissions() -> None:
    specs = [
        ToolSpec(lambda env: {}, "mcp.use", name="a"),
        ToolSpec(lambda env: {}, "chat.use", name="b"),
        ToolSpec(lambda env: {}, "gmail.view", name="c"),
    ]
    assert visible_names(specs, frozenset({"mcp.use", "chat.use"})) == {"a", "b"}
    assert visible_names(specs, ALL) == {"a", "b", "c"}
    assert visible_names(specs, frozenset()) == set()
