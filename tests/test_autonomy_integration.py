from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.action_runner import ActionRunner
from autonomy.evaluation import EvaluationEngine
from autonomy.goals import GoalManager
from autonomy.internal_loop import NiraInternalLoop
from autonomy.plan_executor import PlanExecutor
from autonomy.planning import PlanningEngine
from cognition.model import LanguageModel
from cognition.tool_selector import ToolSelection
from tools.action import Action
from tools.base import Tool
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult


class FakeBrowserSearchTool(Tool):
    name = "browser.search"
    description = "Search the web."
    risk_level = "controlled"

    argument_schema = {
        "query": "string",
    }

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            message=f"Search completed for {arguments['query']}.",
            data={"query": arguments["query"]},
            verified=True,
        )


class FakePlanningModel(LanguageModel):
    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        return '{"steps": ["Search for F1 highlights"]}'


class FakeToolSelector:
    def select(self, instruction: str) -> ToolSelection:
        return ToolSelection(
            success=True,
            action=Action(
                tool_name="browser.search",
                arguments={
                    "query": "F1 highlights",
                },
                description=instruction,
            ),
        )


def test_full_autonomous_execution_pipeline() -> None:
    registry = ToolRegistry()
    registry.register(FakeBrowserSearchTool())

    resolver = ActionResolver(
        registry=registry,
        tool_selector=FakeToolSelector(),
    )

    executor = ToolExecutor(registry)

    action_runner = ActionRunner(
        resolver=resolver,
        executor=executor,
    )

    plan_executor = PlanExecutor(
        action_runner=action_runner,
    )

    planner = PlanningEngine(
        model=FakePlanningModel(),
    )

    goals = GoalManager()

    evaluation_engine = EvaluationEngine()

    loop = NiraInternalLoop(
        goals=goals,
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
    )

    goal = goals.add_goal(
        title="Find F1 highlights",
        priority=9,
    )

    result = loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert result.plan_created

    assert result.execution_started
    assert result.execution_result is not None
    assert result.execution_result.success

    assert result.execution_result.completed_steps == 1

    assert result.evaluation is not None
    assert result.evaluation.success

    assert result.plan is not None
    assert result.plan.status == "completed"

    step = result.plan.steps[0]

    assert step.status == "completed"
    assert step.action is not None
    assert step.action.tool_name == "browser.search"

    assert goal.active_plan is result.plan