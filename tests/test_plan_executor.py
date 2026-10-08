from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.action_runner import ActionRunner
from autonomy.plan_executor import PlanExecutor
from autonomy.planning import Plan, PlanStep
from tools.base import Tool
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult

from cognition.tool_selector import ToolSelection
from tools.action import Action


class FakeOpenTool(Tool):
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


class FakeSearchTool(Tool):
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


def create_executor() -> PlanExecutor:
    registry = ToolRegistry()

    registry.register(FakeOpenTool())
    registry.register(FakeSearchTool())

    resolver = ActionResolver(registry)
    tool_executor = ToolExecutor(registry)

    action_runner = ActionRunner(
        resolver=resolver,
        executor=tool_executor,
    )

    return PlanExecutor(
        action_runner=action_runner,
    )


def test_plan_executor_executes_all_steps() -> None:
    executor = create_executor()

    plan = Plan(
        goal_id="goal-1",
        steps=[
            PlanStep(
                description="Open the browser",
            ),
            PlanStep(
                description="Search for F1 highlights",
            ),
        ],
    )

    result = executor.execute(plan)

    assert result.success
    assert result.completed_steps == 2
    assert result.failed_step is None
    assert plan.status == "completed"

    assert all(
        step.status == "completed"
        for step in plan.steps
    )


def test_plan_executor_stops_when_step_fails() -> None:
    executor = create_executor()

    plan = Plan(
        goal_id="goal-2",
        steps=[
            PlanStep(
                description="Open the browser",
            ),
            PlanStep(
                description="Do something unknown",
            ),
            PlanStep(
                description="Search for F1 highlights",
            ),
        ],
    )

    result = executor.execute(plan)

    assert not result.success
    assert result.completed_steps == 1
    assert result.failed_step is plan.steps[1]
    assert plan.status == "failed"

    assert plan.steps[0].status == "completed"
    assert plan.steps[1].status == "failed"
    assert plan.steps[2].status == "pending"


def test_plan_executor_handles_empty_plan() -> None:
    executor = create_executor()

    plan = Plan(
        goal_id="goal-3",
    )

    result = executor.execute(plan)

    assert result.success
    assert result.completed_steps == 0
    assert result.failed_step is None
    assert plan.status == "completed"


def test_plan_executor_preserves_last_result() -> None:
    executor = create_executor()

    plan = Plan(
        goal_id="goal-4",
        steps=[
            PlanStep(
                description="Search for F1 highlights",
            ),
        ],
    )

    result = executor.execute(plan)

    assert result.success
    assert result.last_result is not None
    assert result.last_result.verified
    assert result.last_result.data["query"] == "F1 highlights"

def test_plan_executor_uses_tool_selector() -> None:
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
    registry.register(FakeOpenTool())

    resolver = ActionResolver(
        registry,
        tool_selector=FakeSelector(),
    )

    tool_executor = ToolExecutor(registry)

    action_runner = ActionRunner(
        resolver=resolver,
        executor=tool_executor,
    )

    executor = PlanExecutor(
        action_runner=action_runner,
    )

    plan = Plan(
        goal_id="goal-selector",
        steps=[
            PlanStep(
                description="Open the browser",
            ),
        ],
    )

    result = executor.execute(plan)

    assert result.success
    assert result.completed_steps == 1
    assert result.failed_step is None
    assert plan.status == "completed"
    assert plan.steps[0].action is not None
    assert plan.steps[0].action.tool_name == "browser.open"
    assert plan.steps[0].status == "completed"