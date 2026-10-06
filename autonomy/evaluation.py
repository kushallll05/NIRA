from dataclasses import dataclass

from autonomy.plan_executor import PlanExecutionResult


@dataclass
class EvaluationResult:
    """
    Evaluation of the outcome of an executed plan.
    """

    success: bool
    goal_progress: float
    needs_retry: bool
    needs_replan: bool
    reason: str


class EvaluationEngine:
    """
    Evaluates the result of plan execution.

    The initial implementation uses deterministic rules.
    More advanced evaluation can later incorporate
    observation and model-based reasoning.
    """

    def evaluate(
        self,
        execution_result: PlanExecutionResult,
    ) -> EvaluationResult:
        """
        Evaluate whether plan execution produced a successful result.
        """

        if execution_result.success:
            return EvaluationResult(
                success=True,
                goal_progress=1.0,
                needs_retry=False,
                needs_replan=False,
                reason="All plan steps completed successfully.",
            )

        if execution_result.completed_steps > 0:
            return EvaluationResult(
                success=False,
                goal_progress=0.0,
                needs_retry=True,
                needs_replan=True,
                reason=(
                    "Plan execution failed after partial progress."
                ),
            )

        return EvaluationResult(
            success=False,
            goal_progress=0.0,
            needs_retry=True,
            needs_replan=False,
            reason="Plan execution failed before any step completed.",
        )