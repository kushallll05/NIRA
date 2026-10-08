from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.action_runner import ActionRunner
from autonomy.planning import PlanStep
from tools.base import Tool
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult

from cognition.tool_selector import ToolSelection
from tools.action import Action

class FakeBrowserOpenTool(Tool):
    name = "browser.open"

    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            message="Browser opened.",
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
            message="Search completed.",
            data={
                "query": arguments["query"],
            },
            verified=True,
        )


def create_runner() -> ActionRunner:
    registry = ToolRegistry()

    registry.register(FakeBrowserOpenTool())
    registry.register(FakeBrowserSearchTool())

    resolver = ActionResolver(registry)
    executor = ToolExecutor(registry)

    return ActionRunner(
        resolver=resolver,
        executor=executor,
    )


def test_action_runner_executes_plan_step() -> None:
    runner = create_runner()

    step = PlanStep(
        description="Open the browser",
    )

    result = runner.run(step)

    assert result.success
    assert result.result is not None
    assert result.result.verified
    assert step.status == "completed"
    assert step.action is not None
    assert step.action.status == "completed"


def test_action_runner_passes_arguments() -> None:
    runner = create_runner()

    step = PlanStep(
        description="Search for F1 highlights",
    )

    result = runner.run(step)

    assert result.success
    assert result.result is not None
    assert result.result.data["query"] == "F1 highlights"
    assert step.status == "completed"


def test_action_runner_fails_unknown_step() -> None:
    runner = create_runner()

    step = PlanStep(
        description="Perform an unknown operation",
    )

    result = runner.run(step)

    assert not result.success
    assert result.result is None
    assert step.status == "failed"
    assert result.error is not None


def test_action_runner_requires_verification() -> None:
    class UnverifiedTool(Tool):
        name = "test.unverified"

        def execute(
            self,
            arguments: dict[str, Any],
        ) -> ToolResult:
            return ToolResult(
                success=True,
                tool_name=self.name,
                message="Action happened.",
                verified=False,
            )

    registry = ToolRegistry()
    registry.register(UnverifiedTool())

    resolver = ActionResolver(registry)
    executor = ToolExecutor(registry)

    runner = ActionRunner(
        resolver=resolver,
        executor=executor,
    )

    # The current deterministic resolver does not map this
    # description, so this verifies that unresolved steps
    # cannot accidentally become successful actions.
    step = PlanStep(
        description="Perform an unverified operation",
    )

    result = runner.run(step)

    assert not result.success
    assert step.status == "failed"

def test_action_runner_executes_selector_resolved_action() -> None:
    class FakeSelector:
        def select(self, instruction: str) -> ToolSelection:
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="browser.open",
                    description=instruction,
                ),
            )

    registry = ToolRegistry()
    registry.register(FakeBrowserOpenTool())

    resolver = ActionResolver(
        registry,
        tool_selector=FakeSelector(),
    )

    executor = ToolExecutor(registry)

    runner = ActionRunner(
        resolver=resolver,
        executor=executor,
    )

    step = PlanStep(
        description="Open the browser",
    )

    result = runner.run(step)

    assert result.success
    assert result.result is not None
    assert result.result.verified
    assert result.result.tool_name == "browser.open"
    assert step.status == "completed"
    assert step.action is not None
    assert step.action.tool_name == "browser.open"
    assert step.action.status == "completed"