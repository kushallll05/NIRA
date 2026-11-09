from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep
from tools.base import Tool
from tools.registry import ToolRegistry
from tools.result import ToolResult
from tools.action import Action

from cognition.tool_selector import ToolSelection

class FakeBrowserOpenTool(Tool):
    name = "browser.open"

    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
        )


class FakeBrowserSearchTool(Tool):
    name = "browser.search"

    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            verified=True,
            data={
                "query": arguments["query"],
            },
        )


def create_registry() -> ToolRegistry:
    registry = ToolRegistry()

    registry.register(FakeBrowserOpenTool())
    registry.register(FakeBrowserSearchTool())

    return registry


def test_resolver_resolves_browser_open() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Open the browser",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action is step.action


def test_resolver_resolves_browser_search() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Search for F1 highlights",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "browser.search"
    assert result.action.arguments["query"] == "F1 highlights"


def test_resolver_rejects_unknown_action() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Do something completely unknown",
    )

    result = resolver.resolve(step)

    assert not result.success
    assert result.action is None
    assert result.error is not None


def test_resolver_rejects_unregistered_tool() -> None:
    registry = ToolRegistry()
    resolver = ActionResolver(registry)

    step = PlanStep(
        description="Open the browser",
    )

    result = resolver.resolve(step)

    assert not result.success
    assert result.action is None
    assert "not registered" in result.error


def test_resolver_rejects_empty_step() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="   ",
    )

    result = resolver.resolve(step)

    assert not result.success
    assert result.action is None

def test_action_resolver_uses_tool_selector():
    class FakeSelector:
        def select(self, instruction):
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="browser.open",
                    description=instruction,
                ),
            )
    registry = ToolRegistry()
    selector = FakeSelector()
    resolver = ActionResolver(
        registry=registry,
        tool_selector=selector,
    )

    step = PlanStep(description="Open the browser")

    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert step.action is result.action    

def test_action_resolver_uses_tool_selector() -> None:
    class FakeSelector:
        def select(self, instruction: str) -> ToolSelection:
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="browser.open",
                    description=instruction,
                ),
            )

    resolver = ActionResolver(
        create_registry(),
        tool_selector=FakeSelector(),
    )

    step = PlanStep(
        description="Open the browser",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action is step.action


def test_action_resolver_resolves_select_youtube_in_browser_navigation() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="Select 'YouTube' in browser navigation")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action.arguments["url"] == "https://www.youtube.com/"


def test_action_resolver_resolves_google_navigation() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="Open Google")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert result.action.arguments["url"] == "https://www.google.com/"


def test_action_resolver_resolves_youtube_search() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="Search for Python tutorials on YouTube")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.open"
    assert "youtube.com/results" in result.action.arguments["url"]
    assert "Python+tutorials" in result.action.arguments["url"]


def test_action_resolver_handles_leading_punctuation() -> None:
    resolver = ActionResolver(create_registry())
    step = PlanStep(description="- Search for Python tutorials")
    result = resolver.resolve(step)

    assert result.success is True
    assert result.action is not None
    assert result.action.tool_name == "browser.search"
    assert result.action.arguments["query"] == "Python tutorials"


def test_action_resolver_resolves_youtube_search_variants() -> None:
    resolver = ActionResolver(create_registry())

    queries = [
        ("YouTube search lo-fi music", "lo-fi+music"),
        ("Search YouTube for cat videos", "cat+videos"),
        ("Search python on YouTube", "python"),
        ("Open YouTube search for jazz", "jazz"),
    ]

    for instruction, expected_param in queries:
        step = PlanStep(description=instruction)
        result = resolver.resolve(step)
        assert result.success is True
        assert result.action is not None
        assert result.action.tool_name == "browser.open"
        assert "youtube.com/results?search_query=" in result.action.arguments["url"]
        assert expected_param in result.action.arguments["url"]


def test_action_resolver_resolves_instagram_and_bare_domains() -> None:
    resolver = ActionResolver(create_registry())

    # 1. Open Instagram
    step = PlanStep(description="Open instagram")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://www.instagram.com/"

    # 2. Bare domain: youtube.com
    step = PlanStep(description="youtube.com")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://youtube.com"

    # 3. Bare domain: instagram.com
    step = PlanStep(description="instagram.com")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://instagram.com"

    # 4. Enter in address bar
    step = PlanStep(description="Enter 'www.instagram.com' in the browser's address bar.")
    res = resolver.resolve(step)
    assert res.success is True
    assert res.action.tool_name == "browser.open"
    assert res.action.arguments["url"] == "https://www.instagram.com"


def test_action_resolver_resolves_search_bar_and_open_and_search() -> None:
    resolver = ActionResolver(create_registry())

    # 1. "open youtube and search python"
    step1 = PlanStep(description="open youtube and search python")
    res1 = resolver.resolve(step1)
    assert res1.success is True
    assert res1.action.tool_name == "browser.open"
    assert res1.action.arguments["url"] == "https://www.youtube.com/results?search_query=python"

    # 2. "In the YouTube search bar, type and press 'Python tutorial'"
    step2 = PlanStep(description="In the YouTube search bar, type and press 'Python tutorial'")
    res2 = resolver.resolve(step2)
    assert res2.success is True
    assert res2.action.tool_name == "browser.open"
    assert res2.action.arguments["url"] == "https://www.youtube.com/results?search_query=Python+tutorial"

    # 3. "Type 'python' in the search bar" -> resolves to browser.search
    step3 = PlanStep(description="Type 'python' in the search bar")
    res3 = resolver.resolve(step3)
    assert res3.success is True
    assert res3.action.tool_name == "browser.search"
    assert res3.action.arguments["query"] == "python"

    # 4. "find spiderman trailer in yotube"
    step4 = PlanStep(description="find spiderman trailer in yotube")
    res4 = resolver.resolve(step4)
    assert res4.success is True
    assert res4.action.tool_name == "browser.open"
    assert res4.action.arguments["url"] == "https://www.youtube.com/results?search_query=spiderman+trailer"

    # 5. "find spiderman trailer on youtube"
    step5 = PlanStep(description="find spiderman trailer on youtube")
    res5 = resolver.resolve(step5)
    assert res5.success is True
    assert res5.action.tool_name == "browser.open"
    assert res5.action.arguments["url"] == "https://www.youtube.com/results?search_query=spiderman+trailer"

    # 6. "open youtube for me" -> opens homepage, does NOT search for "for me"
    step6 = PlanStep(description="open youtube for me")
    res6 = resolver.resolve(step6)
    assert res6.success is True
    assert res6.action.tool_name == "browser.open"
    assert res6.action.arguments["url"] == "https://www.youtube.com/"

    # 7. "open instagram for me" -> opens homepage
    step7 = PlanStep(description="open instagram for me")
    res7 = resolver.resolve(step7)
    assert res7.success is True
    assert res7.action.tool_name == "browser.open"
    assert res7.action.arguments["url"] == "https://www.instagram.com/"

    # 8. "in youtube search animal" -> searches YouTube for animal
    step8 = PlanStep(description="in youtube search animal")
    res8 = resolver.resolve(step8)
    assert res8.success is True
    assert res8.action.tool_name == "browser.open"
    assert res8.action.arguments["url"] == "https://www.youtube.com/results?search_query=animal"


