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

    argument_schema = {
        "query": "string",
    }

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

def test_tool_selector_rejects_invalid_search_arguments() -> None:
    registry = ToolRegistry()
    registry.register(FakeTool())

    model = FakeModel(
        '{"tool_name": "browser.search", '
        '"arguments": {"query": 12345}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select("Search for F1 highlights")

    assert result.success is False
    assert "non-empty string" in result.error


def test_tool_selector_rejects_missing_search_arguments() -> None:
    registry = ToolRegistry()
    registry.register(FakeTool())

    model = FakeModel(
        '{"tool_name": "browser.search", '
        '"arguments": {}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select("Search for F1 highlights")

    assert result.success is False
    assert "query" in result.error

def test_tool_selector_rejects_invalid_integer_argument() -> None:
    class FakeTabTool(Tool):
        name = "browser.switch_tab"
        description = "Switch to a browser tab."
        risk_level = "controlled"

        argument_schema = {
            "index": "integer",
        }

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeTabTool())

    model = FakeModel(
        '{"tool_name": "browser.switch_tab", '
        '"arguments": {"index": "two"}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select("Switch to tab two")

    assert result.success is False
    assert "integer" in result.error

def test_tool_selector_rejects_missing_integer_argument() -> None:
    class FakeTabTool(Tool):
        name = "browser.switch_tab"
        description = "Switch to a browser tab."
        risk_level = "controlled"

        argument_schema = {
            "index": "integer",
        }

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeTabTool())

    model = FakeModel(
        '{"tool_name": "browser.switch_tab", '
        '"arguments": {}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select("Switch to a browser tab")

    assert result.success is False
    assert "index" in result.error

def test_tool_selector_allows_optional_argument() -> None:
    class FakeNewTabTool(Tool):
        name = "browser.new_tab"
        description = "Open a new browser tab."
        risk_level = "controlled"

        argument_schema = {
            "url": "string",
        }

        optional_arguments = {
            "url",
        }

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeNewTabTool())

    model = FakeModel(
        '{"tool_name": "browser.new_tab", '
        '"arguments": {}}'
    )

    selector = ToolSelector(model, registry)

    result = selector.select("Open a new browser tab")

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.new_tab"
    assert result.action.arguments == {}