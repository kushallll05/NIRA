from tools.base import Tool
from tools.registry import ToolRegistry
from tools.result import ToolResult

import pytest


class FakeTool(Tool):
    name = "browser.search"
    description = "Search the web."
    risk_level = "controlled"

    argument_schema = {
        "query": "string",
    }

    optional_arguments = set()

    def execute(self, arguments: dict) -> ToolResult:
        raise NotImplementedError


def test_registry_returns_tool_capabilities() -> None:
    registry = ToolRegistry()

    registry.register(FakeTool())

    capabilities = registry.capabilities()

    assert len(capabilities) == 1

    capability = capabilities[0]

    assert capability["name"] == "browser.search"
    assert capability["description"] == "Search the web."
    assert capability["risk_level"] == "controlled"
    assert capability["argument_schema"] == {
        "query": "string",
    }
    assert capability["optional_arguments"] == []

def test_registry_rejects_duplicate_tool() -> None:
    registry = ToolRegistry()

    registry.register(FakeTool())

    with pytest.raises(ValueError, match="Tool already registered"):
        registry.register(FakeTool())