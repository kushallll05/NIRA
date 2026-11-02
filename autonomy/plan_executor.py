
import re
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

            # Pre-execution check: Do not execute redundant planner steps after the requested outcome is verified.
            if self._is_unnecessary_followup(step, last_result):
                step.mark_completed()
                completed_steps += 1
                continue

            try:
                action_result = self.action_runner.run(step)
            except Exception as error:
                if self._is_unnecessary_followup(step, last_result):
                    step.mark_completed()
                    completed_steps += 1
                    continue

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

            if action_result.result is not None:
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
                if self._is_unnecessary_followup(step, last_result):
                    step.mark_completed()
                    completed_steps += 1
                    continue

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

    @staticmethod
    def _is_unnecessary_followup(
        step: PlanStep,
        last_result: ToolResult | None,
    ) -> bool:
        """
        Check if a step is an unnecessary follow-up after verified navigation.

        If the requested website is already open and independently verified,
        an unnecessary follow-up step must not be executed or cause a false failure report.
        """
        if last_result is None or not last_result.success or not last_result.verified:
            return False

        if last_result.tool_name not in (
            "browser.open",
            "browser.navigate",
            "browser.search",
        ):
            return False

        verified_url = (
            last_result.data.get("url", "")
            if isinstance(last_result.data, dict)
            else ""
        ).lower()

        if not verified_url:
            return False

        desc = step.description.lower().strip()

        # Search or direct interaction steps should never be treated as unnecessary follow-ups
        if any(kw in desc for kw in ("search", "find", "query", "type", "press_key")):
            return False

        # Follow-up browser navigation/selection patterns (e.g. "Select 'YouTube' in browser navigation")
        if "in browser navigation" in desc or re.search(r"select\s+['\"].+?['\"]\s+in\s+browser\s+navigation", desc):
            return True

        # Follow-up app icon or click patterns
        if any(term in desc for term in ("app icon", "icon", "logo")):
            if any(verb in desc for verb in ("click", "tap", "select", "press")):
                return True

        # Redundant follow-up actions mentioning the already open domain/target
        for site in ("youtube", "google", "github", "reddit", "twitter", "wikipedia"):
            if site in desc and site in verified_url:
                if any(verb in desc for verb in ("click", "tap", "select", "open")):
                    return True

        return False
