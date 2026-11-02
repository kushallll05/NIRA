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
from autonomy.recovery import RecoveryEngine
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
    recovery_engine: RecoveryEngine | None = None,
) -> NiraInternalLoop:
    goals = GoalManager()

    return NiraInternalLoop(
        goals=goals,
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
        recovery_engine=recovery_engine,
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
def test_internal_loop_retries_failed_step_on_next_cycle() -> None:
    class RetryTool(Tool):
        name = "test.retry"

        attempts = 0

        def execute(self, arguments: dict[str, Any]) -> ToolResult:
            self.attempts += 1

            if self.attempts == 1:
                return ToolResult(
                    success=False,
                    tool_name=self.name,
                    error="Temporary failure.",
                    verified=False,
                )

            return ToolResult(
                success=True,
                tool_name=self.name,
                message="Retry succeeded.",
                verified=True,
            )

    class RetrySelector:
        def select(self, instruction: str) -> ToolSelection:
            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="test.retry",
                    description=instruction,
                ),
            )

    registry = ToolRegistry()
    retry_tool = RetryTool()
    registry.register(retry_tool)

    resolver = ActionResolver(
        registry,
        tool_selector=RetrySelector(),
    )

    tool_executor = ToolExecutor(registry)

    action_runner = ActionRunner(
        resolver=resolver,
        executor=tool_executor,
    )

    plan_executor = PlanExecutor(
        action_runner=action_runner,
    )

    planner_model = FakePlanningModel(
        response='{"steps": ["Try the operation"]}'
    )

    planner = PlanningEngine(
        model=planner_model,
    )

    evaluation_engine = EvaluationEngine()

    recovery_engine = RecoveryEngine()

    loop = create_loop(
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
        recovery_engine=recovery_engine,
    )

    goal = loop.goals.add_goal(
        title="Retry operation",
        priority=9,
    )

    first = loop.run_cycle()

    assert first.execution_result is not None
    assert not first.execution_result.success

    assert first.recovery_result is not None
    assert first.recovery_result.action == "retry"

    assert goal.active_plan is not None
    assert goal.active_plan.steps[0].status == "pending"

    second = loop.run_cycle()

    assert second.execution_result is not None
    assert second.execution_result.success

    assert second.plan is not None
    assert second.plan.status == "completed"

    assert retry_tool.attempts == 2


def test_internal_loop_replaces_plan_after_recovery_replan():
    class FirstStepTool(Tool):
        name = "test.first"
        description = "Complete the first step."
        risk_level = "safe"
        argument_schema = {}
        optional_arguments = set()

        def execute(self, arguments):
            return ToolResult(
                success=True,
                tool_name=self.name,
                message="First step completed.",
                verified=True,
            )

    class FailingTool(Tool):
        name = "test.failing"
        description = "Fail the second step."
        risk_level = "safe"
        argument_schema = {}
        optional_arguments = set()

        def execute(self, arguments):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Second step failed.",
                verified=False,
            )

    class ReplanSelector:
        def select(self, instruction):
            if "first" in instruction.lower():
                return ToolSelection(
                    success=True,
                    action=Action(
                        tool_name="test.first",
                        description=instruction,
                    ),
                )

            return ToolSelection(
                success=True,
                action=Action(
                    tool_name="test.failing",
                    description=instruction,
                ),
            )

    registry = ToolRegistry()
    registry.register(FirstStepTool())
    registry.register(FailingTool())

    selector = ReplanSelector()

    resolver = ActionResolver(
        registry=registry,
        tool_selector=selector,
    )

    executor = ToolExecutor(registry=registry)
    runner = ActionRunner(
        resolver=resolver,
        executor=executor,
    )

    plan_executor = PlanExecutor(
        action_runner=runner,
    )

    class ReplanModel:
        def generate(self, prompt, system_prompt=None):
            return '{"steps": ["Complete the first step", "Fail the second step"]}'

    planner = PlanningEngine(model=ReplanModel())

    goals = GoalManager()
    goal = goals.add_goal(
        title="Test replanning",
        description="Test recovery replanning.",
    )

    evaluation_engine = EvaluationEngine()

    recovery_engine = RecoveryEngine(
        planner=planner,
        max_replans=2,
    )

    loop = NiraInternalLoop(
        goals=goals,
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
        recovery_engine=recovery_engine,
    )

    result = loop.run_cycle()

    assert result.execution_result is not None
    assert result.execution_result.success is False

    assert result.evaluation is not None
    assert result.evaluation.needs_replan is True

    assert result.recovery_result is not None
    assert result.recovery_result.action == "replan"

    assert result.recovery_result.new_plan is not None
    assert result.plan is result.recovery_result.new_plan
    assert goal.active_plan is result.recovery_result.new_plan


def test_internal_loop_executes_new_goal_after_previous_goal_failed():
    class SuccessTool(Tool):
        name = "test.success"
        description = "Succeeds."
        risk_level = "safe"
        argument_schema = {}
        optional_arguments = set()

        def execute(self, arguments):
            return ToolResult(
                success=True,
                tool_name=self.name,
                message="Completed.",
                verified=True,
            )

    class FailingTool(Tool):
        name = "test.failing"
        description = "Always fails."
        risk_level = "safe"
        argument_schema = {}
        optional_arguments = set()

        def execute(self, arguments):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Fatal execution failure.",
                verified=False,
            )

    class DynamicSelector:
        def select(self, instruction):
            if "failing" in instruction.lower():
                return ToolSelection(
                    success=True,
                    action=Action(tool_name="test.failing", description=instruction),
                )
            return ToolSelection(
                success=True,
                action=Action(tool_name="test.success", description=instruction),
            )

    registry = ToolRegistry()
    registry.register(SuccessTool())
    registry.register(FailingTool())

    resolver = ActionResolver(registry=registry, tool_selector=DynamicSelector())
    executor = ToolExecutor(registry=registry)
    runner = ActionRunner(resolver=resolver, executor=executor)
    plan_executor = PlanExecutor(action_runner=runner)

    class DynamicModel:
        def generate(self, prompt, system_prompt=None):
            if "failing" in prompt.lower():
                return '{"steps": ["Run failing action"]}'
            return '{"steps": ["Run successful action"]}'

    planner = PlanningEngine(model=DynamicModel())
    goals = GoalManager()

    # Add Goal 1 that fails
    goal1 = goals.add_goal(title="Failing task", priority=5)

    evaluation_engine = EvaluationEngine()
    recovery_engine = RecoveryEngine(planner=planner, max_replans=0, max_retries=0)

    loop = NiraInternalLoop(
        goals=goals,
        planner=planner,
        plan_executor=plan_executor,
        evaluation_engine=evaluation_engine,
        recovery_engine=recovery_engine,
    )

    # Cycle 1: Goal 1 executes and fails; recovery exhausts and halts
    res1 = loop.run_cycle()
    assert res1.execution_result is not None
    assert res1.execution_result.success is False
    assert goal1.status == "failed"

    # Now add Goal 2 (new independent request)
    goal2 = goals.add_goal(title="Successful task", priority=5)

    # Cycle 2: Goal 2 must be picked and executed successfully
    res2 = loop.run_cycle()
    assert res2.execution_result is not None
    assert res2.execution_result.success is True
    assert res2.plan is not None
    assert res2.plan.goal_id == goal2.goal_id
    assert goal2.status == "completed"