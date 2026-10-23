
from dataclasses import dataclass, field

from autonomy.action_runner import ActionRunner
from autonomy.planning import Plan, PlanStep
from tools.result import ToolResult


@dataclass
class PlanExecutionResult:
    """Result of executing a plan."""

    success: bool
    completed_steps: int
    failed_step: PlanStep | None = None
    last_result: ToolResult | None = None
    errors: list[str] = field(default_factory=list)


class PlanExecutor:
    """Execute pending plan steps in order, stopping on failure."""

    def __init__(self, action_runner: ActionRunner) -> None:
        self.action_runner = action_runner

    def execute(self, plan: Plan) -> PlanExecutionResult:
        """Execute pending steps and maintain consistent plan state."""

        if plan.status == "running":
            return PlanExecutionResult(
                success=False,
                completed_steps=0,
                errors=["This plan is already marked as running."],
            )


        completed_steps = 0
        errors: list[str] = []
        last_result: ToolResult | None = None

        plan.status = "running"

        while True:
            step = plan.current_step

            if step is None:
                if all(s.status == "completed" for s in plan.steps):
                    plan.status = "completed"
                    return PlanExecutionResult(
                        success=True,
                        completed_steps=completed_steps,
                        last_result=last_result,
                        errors=errors,
                    )

                plan.status = "failed"
                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    last_result=last_result,
                    errors=["Plan contains unfinished or failed steps."],
                )

            step.mark_running()

            try:
                action_result = self.action_runner.run(step)
            except Exception as error:
                step.mark_failed()
                plan.status = "failed"
                errors.append(f"Step '{step.description}' failed: {error}")

                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    failed_step=step,
                    last_result=last_result,
                    errors=errors,
                )

            last_result = action_result.result

            if not action_result.success:
                step.mark_failed()
                plan.status = "failed"

                if action_result.error:
                    errors.append(action_result.error)
                else:
                    errors.append(
                        f"Step '{step.description}' failed without an error message."
                    )

                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    failed_step=step,
                    last_result=last_result,
                    errors=errors,
                )

            step.mark_completed()
            completed_steps += 1
