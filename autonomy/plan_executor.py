
from dataclasses import dataclass, field

from autonomy.action_runner import ActionRunner
from autonomy.planning import Plan, PlanStep
from tools.result import ToolResult


@dataclass
class PlanExecutionResult:
    """Result of executing a plan."""

    success: bool
    completed_steps: int
    waiting_for_approval: bool = False
    failed_step: PlanStep | None = None
    waiting_step: PlanStep | None = None
    last_result: ToolResult | None = None
    errors: list[str] = field(default_factory=list)


class PlanExecutor:
    """Execute and resume plan steps in order."""

    def __init__(self, action_runner: ActionRunner) -> None:
        self.action_runner = action_runner

    def execute(self, plan: Plan) -> PlanExecutionResult:
        """Execute pending steps until completion, failure, or approval."""
        if not plan.steps:
            plan.status = "completed"
            return PlanExecutionResult(
                success=True,
                completed_steps=0,
            )
        if plan.status == "running":
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                errors=["This plan is already marked as running."],
            )

        if plan.has_failed_step:
            plan.status = "failed"
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                errors=["Plan contains a failed step."],
            )

        if plan.is_waiting_for_approval:
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                waiting_for_approval=True,
                waiting_step=plan.waiting_step,
                errors=["Plan is waiting for user approval."],
            )

        return self._execute_pending_steps(plan)

    def resume(self, plan: Plan) -> PlanExecutionResult:
        """Resume a plan after its pending approval has been granted."""

        if plan.status == "running":
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                errors=["This plan is already marked as running."],
            )

        step = plan.waiting_step

        if step is None:
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                errors=["Plan has no step waiting for approval."],
            )

        plan.status = "running"

        action_result = self.action_runner.resume_approved(step)

        if action_result.waiting_for_approval:
            plan.status = "waiting_for_approval"
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                waiting_for_approval=True,
                waiting_step=step,
                last_result=action_result.result,
            )

        if not action_result.success:
            step.mark_failed()
            plan.status = "failed"

            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                failed_step=step,
                last_result=action_result.result,
                errors=[
                    action_result.error or "Approved step failed."
                ],
            )

        return self._execute_pending_steps(
            plan,
            completed_steps=1,
            last_result=action_result.result,
        )

    def _execute_pending_steps(
        self,
        plan: Plan,
        completed_steps: int = 0,
        last_result: ToolResult | None = None,
    ) -> PlanExecutionResult:
        """Execute remaining pending steps."""

        errors: list[str] = []
        plan.status = "running"

        while True:
            step = plan.current_step

            if step is None:
                if plan.is_complete:
                    plan.status = "completed"
                    return PlanExecutionResult(
                        success=True,
                        completed_steps=completed_steps,
                        last_result=last_result,
                        errors=errors,
                    )

                if plan.is_waiting_for_approval:
                    plan.status = "waiting_for_approval"
                    return PlanExecutionResult(
                        success=False,
                        completed_steps=completed_steps,
                        waiting_for_approval=True,
                        waiting_step=plan.waiting_step,
                        last_result=last_result,
                    )

                plan.status = "failed"
                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    last_result=last_result,
                    errors=[
                        "Plan contains unfinished or failed steps."
                    ],
                )

            try:
                action_result = self.action_runner.run(step)
            except Exception as error:
                step.mark_failed()
                plan.status = "failed"

                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    failed_step=step,
                    last_result=last_result,
                    errors=[
                        f"Step '{step.description}' failed: {error}"
                    ],
                )

            last_result = action_result.result

            if action_result.waiting_for_approval:
                plan.status = "waiting_for_approval"
                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    waiting_for_approval=True,
                    waiting_step=step,
                    last_result=last_result,
                )

            if not action_result.success:
                step.mark_failed()
                plan.status = "failed"

                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    failed_step=step,
                    last_result=last_result,
                    errors=[
                        action_result.error
                        or f"Step '{step.description}' failed."
                    ],
                )

            step.mark_completed()
            completed_steps += 1
