from typing import Any

from autonomy.action_resolver import ActionResolver
from autonomy.action_runner import ActionRunner
from autonomy.goals import GoalManager
from autonomy.plan_executor import PlanExecutor
from autonomy.planning import PlanningEngine
from autonomy.internal_loop import NiraInternalLoop
from autonomy.evaluation import EvaluationEngine

from cognition.model import LanguageModel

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


def create_plan_executor() -> PlanExecutor:
    registry = ToolRegistry()

    registry.register(FakeBrowserOpenTool())
    registry.register(FakeBrowserSearchTool())

    resolver = ActionResolver(registry)

    tool_executor = ToolExecutor(
        registry,
    )

    action_runner = ActionRunner(
        resolver=resolver,
        executor=tool_executor,
    )

    return PlanExecutor(
        action_runner=action_runner,
    )
class FakePlanningModel(LanguageModel):
    """Deterministic model for internal-loop tests."""

    def __init__(self, response: str) -> None:
        self.response = response
        self.call_count = 0

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        self.call_count += 1
        return self.response


def create_loop(
    planner: PlanningEngine | None = None,
    plan_executor: PlanExecutor | None = None,
    evaluation_engine: EvaluationEngine | None = None,
) -> NiraInternalLoop:
    goals = GoalManager()

    return NiraInternalLoop(
        goals=goals,
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
    )

def test_internal_loop_runs_cycle() -> None:
    loop = create_loop()

    result = loop.run_cycle()

    assert loop.cycle_count == 1

    assert result.observed
    assert result.state_updated
    assert not result.work_available
    assert not result.action_needed
    assert not result.plan_created
    assert result.plan is None
    assert result.timestamp is not None


def test_internal_loop_counts_cycles() -> None:
    loop = create_loop()

    loop.run_cycle()
    loop.run_cycle()
    loop.run_cycle()

    assert loop.cycle_count == 3


def test_internal_loop_detects_pending_goal() -> None:
    loop = create_loop()

    loop.goals.add_goal(
        title="Finish Nira memory system",
        priority=8,
    )

    result = loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert not result.plan_created
    assert result.plan is None


def test_internal_loop_creates_plan_for_pending_goal() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Design the feature", '
            '"Implement the feature", '
            '"Test the feature"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    loop = create_loop(
        planner=planner,
    )

    goal = loop.goals.add_goal(
        title="Build Nira feature",
        priority=9,
    )

    result = loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert result.plan_created

    assert result.plan is not None
    assert result.plan.goal_id == goal.goal_id

    assert goal.active_plan is result.plan
    assert len(result.plan.steps) == 3

    assert model.call_count == 1


def test_internal_loop_reuses_existing_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"First step", '
            '"Second step"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    loop = create_loop(
        planner=planner,
    )

    goal = loop.goals.add_goal(
        title="Continue Nira",
        priority=9,
    )

    first_result = loop.run_cycle()

    assert first_result.plan_created
    assert first_result.plan is not None

    second_result = loop.run_cycle()

    assert not second_result.plan_created
    assert second_result.plan is first_result.plan

    assert goal.active_plan is first_result.plan
    assert model.call_count == 1

def test_internal_loop_executes_created_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Open the browser", '
            '"Search for F1 highlights"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    plan_executor = create_plan_executor()

    loop = create_loop(
        planner=planner,
        plan_executor=plan_executor,
    )

    goal = loop.goals.add_goal(
        title="Find F1 highlights",
        priority=9,
    )

    result = loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert result.plan_created
    assert result.plan is not None

    assert result.execution_started
    assert result.execution_result is not None
    assert result.execution_result.success

    assert result.execution_result.completed_steps == 2

    assert result.plan.status == "completed"

    assert all(
        step.status == "completed"
        for step in result.plan.steps
    )

    assert goal.active_plan is result.plan    

def test_internal_loop_evaluates_successful_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Open the browser", '
            '"Search for F1 highlights"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    plan_executor = create_plan_executor()
    evaluation_engine = EvaluationEngine()

    loop = create_loop(
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
    )

    loop.goals.add_goal(
        title="Find F1 highlights",
        priority=9,
    )

    result = loop.run_cycle()

    assert result.execution_started
    assert result.execution_result is not None
    assert result.execution_result.success

    assert result.evaluation is not None
    assert result.evaluation.success
    assert result.evaluation.goal_progress == 1.0
    assert not result.evaluation.needs_retry
    assert not result.evaluation.needs_replan

def test_internal_loop_evaluates_failed_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Open the browser", '
            '"Do something unknown"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    plan_executor = create_plan_executor()
    evaluation_engine = EvaluationEngine()

    loop = create_loop(
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
    )

    loop.goals.add_goal(
        title="Perform browser task",
        priority=9,
    )

    result = loop.run_cycle()

    assert result.execution_started
    assert result.execution_result is not None
    assert not result.execution_result.success

    assert result.evaluation is not None
    assert not result.evaluation.success
    assert result.evaluation.needs_retry
    assert result.evaluation.needs_replan  
      
def test_internal_loop_executes_selector_resolved_plan() -> None:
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

    tool_executor = ToolExecutor(registry)

    action_runner = ActionRunner(
        resolver=resolver,
        executor=tool_executor,
    )

    plan_executor = PlanExecutor(
        action_runner=action_runner,
    )

    model = FakePlanningModel(
        response='{"steps": ["Open the browser"]}'
    )

    planner = PlanningEngine(
        model=model,
    )

    loop = create_loop(
        planner=planner,
        plan_executor=plan_executor,
    )

    goal = loop.goals.add_goal(
        title="Open browser through selector",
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

    assert result.plan is not None
    assert result.plan.status == "completed"

    assert result.plan.steps[0].action is not None
    assert result.plan.steps[0].action.tool_name == "browser.open"

    assert goal.active_plan is result.plan