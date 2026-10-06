from dataclasses import dataclass

from autonomy.evaluation import EvaluationResult
from autonomy.goals import Goal
from autonomy.plan_executor import PlanExecutionResult
from autonomy.planning import Plan, PlanningEngine


@dataclass
class RecoveryResult:
    """
    Describes what Nira decided to do after an unsuccessful
    plan execution.
    """

    recovered: bool
    action: str
    new_plan: Plan | None = None
    reason: str = ""


class RecoveryEngine:
    """
    Handles recovery decisions after plan evaluation.

    Recovery can retry the failed plan or create a new plan.
    """

    def __init__(
        self,
        planner: PlanningEngine | None = None,
        max_replans: int = 2,
    ) -> None:
        self.planner = planner
        self.max_replans = max_replans
        self._replan_counts: dict[str, int] = {}

    def recover(
        self,
        goal: Goal,
        evaluation: EvaluationResult,
        execution_result: PlanExecutionResult | None = None,
    ) -> RecoveryResult:
        """
        Decide and prepare the next recovery action.
        """

        if evaluation.success:
            return RecoveryResult(
                recovered=True,
                action="continue",
                reason="No recovery required.",
            )

        if not evaluation.needs_replan:
            if execution_result is not None:
                failed_step = execution_result.failed_step

                if failed_step is not None:
                    failed_step.status = "pending"

            return RecoveryResult(
                recovered=True,
                action="retry",
                reason="Reset the failed step for another attempt.",
            )

        if self.planner is None:
            return RecoveryResult(
                recovered=False,
                action="stop",
                reason="No planning engine available for replanning.",
            )

        replan_count = self._replan_counts.get(
            goal.goal_id,
            0,
        )

        if replan_count >= self.max_replans:
            return RecoveryResult(
                recovered=False,
                action="stop",
                reason="Maximum replan limit reached.",
            )

        self._replan_counts[goal.goal_id] = (
            replan_count + 1
        )

        goal.active_plan = None

        new_plan = self.planner.create_plan(goal)

        return RecoveryResult(
            recovered=True,
            action="replan",
            new_plan=new_plan,
            reason="Created a new plan after execution failure.",
        )