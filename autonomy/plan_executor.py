from dataclasses import dataclass, field

from autonomy.action_runner import ActionRunner
from autonomy.planning import Plan, PlanStep
from tools.result import ToolResult


@dataclass
class PlanExecutionResult:
    """
    Result of executing a complete plan.
    """

    success: bool
    completed_steps: int
    failed_step: PlanStep | None = None
    last_result: ToolResult | None = None
    errors: list[str] = field(default_factory=list)


class PlanExecutor:
    """
    Executes the steps of a plan in order.

    Execution stops immediately when a step fails.
    """

    def __init__(
        self,
        action_runner: ActionRunner,
    ) -> None:
        self.action_runner = action_runner

    def execute(
        self,
        plan: Plan,
    ) -> PlanExecutionResult:
        """
        Execute all pending steps in a plan.
        """

        completed_steps = 0
        errors: list[str] = []
        last_result: ToolResult | None = None

        plan.status = "running"

        while True:
            step = plan.current_step

            if step is None:
                plan.status = "completed"

                return PlanExecutionResult(
                    success=True,
                    completed_steps=completed_steps,
                    last_result=last_result,
                    errors=errors,
                )

            result = self.action_runner.run(step)

            last_result = result.result

            if not result.success:
                plan.status = "failed"

                if result.error:
                    errors.append(result.error)

                return PlanExecutionResult(
                    success=False,
                    completed_steps=completed_steps,
                    failed_step=step,
                    last_result=last_result,
                    errors=errors,
                )

            completed_steps += 1