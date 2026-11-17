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


def test_tool_selector_resolves_select_youtube_in_browser_navigation() -> None:
    class FakeOpenTool(Tool):
        name = "browser.open"
        description = "Open a webpage."
        risk_level = "controlled"
        argument_schema = {"url": "string"}

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeOpenTool())
    selector = ToolSelector(FakeModel(""), registry)

    result = selector.select("Select 'YouTube' in browser navigation")
    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action.arguments["url"] == "https://www.youtube.com/"


def test_tool_selector_resolves_google_navigation() -> None:
    class FakeOpenTool(Tool):
        name = "browser.open"
        description = "Open a webpage."
        risk_level = "controlled"
        argument_schema = {"url": "string"}

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeOpenTool())
    selector = ToolSelector(FakeModel(""), registry)

    result = selector.select("Open Google")
    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action.arguments["url"] == "https://www.google.com/"


def test_tool_selector_resolves_youtube_search() -> None:
    class FakeOpenTool(Tool):
        name = "browser.open"
        description = "Open a webpage."
        risk_level = "controlled"
        argument_schema = {"url": "string"}

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeOpenTool())
    selector = ToolSelector(FakeModel(""), registry)

    result = selector.select("Search for Python tutorials on YouTube")
    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert "youtube.com/results" in result.action.arguments["url"]
    assert "Python+tutorials" in result.action.arguments["url"]


def test_tool_selector_prevents_navigation_to_unrelated_website_for_search() -> None:
    class FakeOpenTool(Tool):
        name = "browser.open"
        description = "Open a webpage."
        risk_level = "controlled"
        argument_schema = {"url": "string"}

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeTool())
    registry.register(FakeOpenTool())

    # Model erroneously returns python.org navigation for search
    model = FakeModel(
        '{"tool_name": "browser.open", '
        '"arguments": {"url": "https://www.python.org"}}'
    )
    selector = ToolSelector(model, registry)

    result = selector.select("Search for Python tutorials")
    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.search"
    assert result.action.arguments["query"] == "Python tutorials"


def test_tool_selector_resolves_open_and_search_and_search_bar() -> None:
    class FakeOpenTool(Tool):
        name = "browser.open"
        description = "Open a webpage."
        risk_level = "controlled"
        argument_schema = {"url": "string"}

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    class FakeSearchTool(Tool):
        name = "browser.search"
        description = "Search."
        risk_level = "controlled"
        argument_schema = {"query": "string"}

        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeOpenTool())
    registry.register(FakeSearchTool())
    selector = ToolSelector(FakeModel(""), registry)

    # 1. "open youtube and search python"
    res1 = selector.select("open youtube and search python")
    assert res1.success is True
    assert res1.action.tool_name == "browser.open"
    assert res1.action.arguments["url"] == "https://www.youtube.com/results?search_query=python"

    # 2. "In the YouTube search bar, type and press 'Python tutorial'"
    res2 = selector.select("In the YouTube search bar, type and press 'Python tutorial'")
    assert res2.success is True
    assert res2.action.tool_name == "browser.open"
    assert res2.action.arguments["url"] == "https://www.youtube.com/results?search_query=Python+tutorial"

    # 3. "Type 'python' in the search bar"
    res3 = selector.select("Type 'python' in the search bar")
    assert res3.success is True
    assert res3.action.tool_name == "browser.search"
    assert res3.action.arguments["query"] == "python"


def test_tool_selector_resolves_duckduckgo_and_bing_search() -> None:
    class FakeOpenTool(Tool):
        name = "browser.open"
        description = "Open a webpage."
        risk_level = "controlled"
        argument_schema = {"url": "string"}
        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    class FakeSearchTool(Tool):
        name = "browser.search"
        description = "Search."
        risk_level = "controlled"
        argument_schema = {"query": "string", "engine": "string"}
        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeOpenTool())
    registry.register(FakeSearchTool())
    selector = ToolSelector(FakeModel(""), registry)

    # DuckDuckGo
    res_ddg = selector.select("search duckduckgo for quantum computing")
    assert res_ddg.success is True
    assert res_ddg.action.tool_name == "browser.search"
    assert res_ddg.action.arguments["engine"] == "duckduckgo"
    assert "quantum computing" in res_ddg.action.arguments["query"]

    # Bing
    res_bing = selector.select("search bing for nvidia rtx 5090")
    assert res_bing.success is True
    assert res_bing.action.tool_name == "browser.search"
    assert res_bing.action.arguments["engine"] == "bing"
    assert "nvidia rtx 5090" in res_bing.action.arguments["query"]


def test_tool_selector_resolves_scrape_and_check_online() -> None:
    class FakeWebResearchTool(Tool):
        name = "learning.web_research"
        description = "Research a topic on the web."
        risk_level = "safe"
        argument_schema = {"topic": "string"}
        def execute(self, arguments: dict) -> ToolResult:
            raise NotImplementedError

    registry = ToolRegistry()
    registry.register(FakeWebResearchTool())
    selector = ToolSelector(FakeModel(""), registry)

    # 1. Check online and scrape
    res1 = selector.select("Check online and scrape more information about NVIDIA case")
    assert res1.success is True
    assert res1.action.tool_name == "learning.web_research"
    assert "nvidia case" in res1.action.arguments["topic"].lower()

    # 2. Scrape more information
    res2 = selector.select("Scrape more information about the defendant")
    assert res2.success is True
    assert res2.action.tool_name == "learning.web_research"
    assert "defendant" in res2.action.arguments["topic"].lower()


