from dataclasses import dataclass

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep
from tools.executor import ToolExecutor
from tools.result import ToolResult


@dataclass
class ActionRunResult:
    """
    Result of resolving and executing one plan step.
    """

    success: bool
    result: ToolResult | None = None
    error: str | None = None


class ActionRunner:
    """
    Resolves a plan step and executes the resulting action.
    """

    def __init__(
        self,
        resolver: ActionResolver,
        executor: ToolExecutor,
    ) -> None:
        self.resolver = resolver
        self.executor = executor

    
    def run(
        self,
        step: PlanStep,
    ) -> ActionRunResult:
        """Resolve and execute one plan step safely."""

        step.mark_running()

        try:
            resolution = self.resolver.resolve(step)

            if not resolution.success:
                step.mark_failed()
                return ActionRunResult(
                    success=False,
                    error=resolution.error or "Action resolution failed.",
                )

            action = resolution.action

            if action is None:
                step.mark_failed()
                return ActionRunResult(
                    success=False,
                    error="Action resolution returned no action.",
                )

            result = self.executor.execute_action(action)

            if result.success and result.verified:
                step.mark_completed()
                return ActionRunResult(
                    success=True,
                    result=result,
                )

            step.mark_failed()
            return ActionRunResult(
                success=False,
                result=result,
                error=result.error or "Action execution was not verified.",
            )

        except Exception as error:
            step.mark_failed()
            return ActionRunResult(
                success=False,
                error=f"Action step failed unexpectedly: {error}",
            )
