from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep
from tools.base import Tool
from tools.registry import ToolRegistry
from tools.result import ToolResult
from tools.action import Action

from cognition.tool_selector import ToolSelection

class FakeBrowserOpenTool(Tool):
    name = "test.browser_open"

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
    name = "test.browser_search"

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
    assert result.action.tool_name == "test.browser_open"
    assert result.action is step.action


def test_resolver_resolves_browser_search() -> None:
    resolver = ActionResolver(create_registry())

    step = PlanStep(
        description="Search for F1 highlights",
    )

    result = resolver.resolve(step)

    assert result.success
    assert result.action is not None
    assert result.action.tool_name == "test.browser_search"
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
                    tool_name="test.browser_open",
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
    assert result.action.tool_name == "test.browser_open"
    assert step.action is result.action    

def test_action_resolver_uses_tool_selector() -> None:
    class FakeSelector:
        def select(self, instruction: str) -> ToolSelection:
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="test.browser_open",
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
    assert result.action.tool_name == "test.browser_open"
    assert result.action is step.action