from cognition.model import LanguageModel
from cognition.tool_selector import ToolSelector
from tools.base import Tool
from tools.registry import ToolRegistry
from tools.result import ToolResult


class FakeModel(LanguageModel):
    def __init__(self, response: str) -> None:
        self.response = response

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        return self.response


class FakeTool(Tool):
    name = "browser.search"
    description = "Search the web."
    risk_level = "controlled"

    def execute(self, arguments: dict) -> ToolResult:
        raise NotImplementedError


def test_tool_selector_selects_registered_tool() -> None:
    registry = ToolRegistry()
    registry.register(FakeTool())

    model = FakeModel(
        '{"tool_name": "browser.search", '
        '"arguments": {"query": "F1 highlights"}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select(
        "Search for F1 highlights"
    )

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.search"
    assert result.action.arguments["query"] == "F1 highlights"


def test_tool_selector_rejects_unknown_tool() -> None:
    registry = ToolRegistry()

    model = FakeModel(
        '{"tool_name": "browser.destroy", "arguments": {}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select("Destroy the browser")

    assert result.success is False
    assert "not registered" in result.error


def test_tool_selector_rejects_invalid_json() -> None:
    registry = ToolRegistry()

    model = FakeModel("not valid json")

    selector = ToolSelector(model, registry)

    result = selector.select("Open the browser")

    assert result.success is False
    assert "invalid JSON" in result.error