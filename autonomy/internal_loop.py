from dataclasses import dataclass
from datetime import datetime

from autonomy.goals import GoalManager
from autonomy.planning import Plan, PlanningEngine
from autonomy.plan_executor import PlanExecutionResult, PlanExecutor
from autonomy.evaluation import EvaluationEngine, EvaluationResult


@dataclass
class InternalCycleResult:
    """
    Result of one complete internal cycle.
    """

    observed: bool
    state_updated: bool
    work_available: bool
    action_needed: bool

    plan_created: bool
    plan: Plan | None

    execution_started: bool
    execution_result: PlanExecutionResult | None
    evaluation: EvaluationResult | None

    timestamp: datetime


class NiraInternalLoop:
    """
    Nira's continuous decision and execution loop.

    The loop observes available work, determines whether
    action is needed, creates a plan when necessary, and
    executes the plan through the controlled action layer.
    """

    def __init__(
        self,
        goals: GoalManager,
        planner: PlanningEngine | None = None,
        plan_executor: PlanExecutor | None = None,
        evaluation_engine: EvaluationEngine | None = None,
        
    ) -> None:
        self.goals = goals
        self.planner = planner
        self.plan_executor = plan_executor
        self.evaluation_engine = evaluation_engine

        self.cycle_count = 0

    def run_cycle(self) -> InternalCycleResult:
        """
        Execute one internal cycle.
        """

        self.cycle_count += 1

        observed = self.observe()
        state_updated = self.update_internal_state()

        work_available = self.check_pending_work()

        action_needed = self.decide_action(
            work_available=work_available,
        )

        plan_created = False
        plan = None

        if action_needed:
            plan, plan_created = self.ensure_plan()

        execution_started = False
        execution_result = None
        evaluation = None

        if plan is not None and self.plan_executor is not None:
            execution_started = True
            execution_result = self.execute_plan(plan)

            if (
                execution_result is not None
                and self.evaluation_engine is not None
         ):
                evaluation = self.evaluation_engine.evaluate(
                    execution_result
             )

        return InternalCycleResult(
            observed=observed,
            state_updated=state_updated,
            work_available=work_available,
            action_needed=action_needed,
            plan_created=plan_created,
            plan=plan,
            execution_started=execution_started,
            execution_result=execution_result,
            evaluation=evaluation,
            timestamp=datetime.now().astimezone(),
        )

    def observe(self) -> bool:
        """
        Observe the current environment.
        """

        return True

    def update_internal_state(self) -> bool:
        """
        Update Nira's internal state.
        """

        return True

    def check_pending_work(self) -> bool:
        """Check whether Nira has pending goals."""

        return self.goals.has_pending_work()

    def decide_action(
        self,
        work_available: bool,
    ) -> bool:
        """
        Decide whether the current cycle requires action.
        """

        return work_available

    def ensure_plan(self) -> tuple[Plan | None, bool]:
        """
        Return an existing plan or create one when possible.
        """

        goal = self.goals.get_next_pending_goal()

        if goal is None:
            return None, False

        if goal.active_plan is not None:
            return goal.active_plan, False

        if self.planner is None:
            return None, False

        plan = self.planner.create_plan(goal)

        return plan, True

    def execute_plan(
        self,
        plan: Plan,
    ) -> PlanExecutionResult | None:
        """
        Execute a plan through the controlled plan executor.
        """

        if self.plan_executor is None:
            return None

        return self.plan_executor.execute(plan)