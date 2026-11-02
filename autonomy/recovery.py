
from dataclasses import dataclass

from autonomy.evaluation import EvaluationResult
from autonomy.goals import Goal
from autonomy.plan_executor import PlanExecutionResult
from autonomy.planning import Plan, PlanningEngine


@dataclass
class RecoveryResult:
    """Describes recovery after unsuccessful plan execution."""

    recovered: bool
    action: str
    new_plan: Plan | None = None
    reason: str = ""


class RecoveryEngine:
    """Handles bounded retries and replanning."""

    def __init__(
        self,
        planner: PlanningEngine | None = None,
        max_replans: int = 2,
        max_retries: int = 2,
    ) -> None:
        if max_replans < 0 or max_retries < 0:
            raise ValueError("Recovery limits cannot be negative.")

        self.planner = planner
        self.max_replans = max_replans
        self.max_retries = max_retries

        self._replan_counts: dict[str, int] = {}
        self._retry_counts: dict[tuple[str, str], int] = {}

    def recover(
        self,
        goal: Goal,
        evaluation: EvaluationResult,
        execution_result: PlanExecutionResult | None = None,
    ) -> RecoveryResult:

        if evaluation.success:
            return RecoveryResult(
                recovered=True,
                action="continue",
                reason="No recovery required.",
            )

        if evaluation.needs_replan:
            if self.planner is None:
                return RecoveryResult(
                    recovered=False,
                    action="stop",
                    reason="No planning engine available for replanning.",
                )

            count = self._replan_counts.get(goal.goal_id, 0)

            if count >= self.max_replans:
                return RecoveryResult(
                    recovered=False,
                    action="stop",
                    reason="Maximum replan limit reached.",
                )

            self._replan_counts[goal.goal_id] = count + 1
            goal.active_plan = None

            try:
                new_plan = self.planner.create_plan(goal)
            except Exception:
                self._replan_counts[goal.goal_id] -= 1
                raise

            return RecoveryResult(
                recovered=True,
                action="replan",
                new_plan=new_plan,
                reason="Created a new plan after execution failure.",
            )

        failed_step = (
            execution_result.failed_step
            if execution_result is not None
            else None
        )

        if failed_step is None:
            return RecoveryResult(
                recovered=True,
                action="retry",
                reason="Retry requested by evaluation.",
            )

        key = (goal.goal_id, failed_step.step_id)
        retries = self._retry_counts.get(key, 0)

        if retries >= self.max_retries:
            return RecoveryResult(
                recovered=False,
                action="stop",
                reason="Maximum retry limit reached for failed step.",
            )

        self._retry_counts[key] = retries + 1
        failed_step.mark_pending()

        return RecoveryResult(
            recovered=True,
            action="retry",
            reason=f"Retry {retries + 1} of {self.max_retries}.",
        )
