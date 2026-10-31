
from dataclasses import dataclass

from autonomy.action_resolver import ActionResolver
from autonomy.planning import PlanStep
from tools.executor import ToolExecutor
from tools.result import ToolResult


@dataclass
class ActionRunResult:
    """Result of resolving and executing one plan step."""

    success: bool
    waiting_for_approval: bool = False
    result: ToolResult | None = None
    error: str | None = None


class ActionRunner:
    """Resolves and executes plan steps safely."""

    def __init__(
        self,
        resolver: ActionResolver,
        executor: ToolExecutor,
    ) -> None:
        self.resolver = resolver
        self.executor = executor

    def run(self, step: PlanStep) -> ActionRunResult:
        """Resolve and execute a plan step."""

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

            step.attach_action(action)
            result = self.executor.execute_action(action)

            data = result.data if isinstance(result.data, dict) else {}

            if data.get("authorization_status") == "require_approval":
                request_id = data.get("approval_request_id")

                if request_id:
                    step.set_approval_request(request_id)

                step.mark_waiting_for_approval()

                return ActionRunResult(
                    success=False,
                    waiting_for_approval=True,
                    result=result,
                )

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

    def resume_approved(self, step: PlanStep) -> ActionRunResult:
        """Resume a step after its approval request is approved."""

        request_id = step.approval_request_id

        if not request_id:
            return ActionRunResult(
                success=False,
                error="Plan step has no approval request ID.",
            )

        if step.action is None:
            step.mark_failed()
            return ActionRunResult(
                success=False,
                error="Plan step has no associated action.",
            )

        try:
            result = self.executor.execute_approved(request_id)

            if result.success and result.verified:
                step.clear_approval_request()
                step.mark_completed()

                return ActionRunResult(
                    success=True,
                    result=result,
                )

            data = result.data if isinstance(result.data, dict) else {}

            if data.get("authorization_status") == "require_approval":
                step.mark_waiting_for_approval()
                return ActionRunResult(
                    success=False,
                    waiting_for_approval=True,
                    result=result,
                )

            step.mark_failed()

            return ActionRunResult(
                success=False,
                result=result,
                error=result.error or "Approved action execution failed.",
            )

        except Exception as error:
            step.mark_failed()
            return ActionRunResult(
                success=False,
                error=f"Approved action failed unexpectedly: {error}",
            )
