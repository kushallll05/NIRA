from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from learning.demonstration.models import Workflow
from learning.demonstration.storage import WorkflowStore
from tools.executor import ToolExecutor
from tools.result import ToolResult


@dataclass
class WorkflowExecutionResult:
    """Outcome of an adapted workflow execution."""

    workflow_id: str
    title: str
    success: bool
    completed_steps: int
    total_steps: int
    step_results: list[ToolResult] = field(default_factory=list)
    failed_step_index: int | None = None
    error: str | None = None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class WorkflowRunner:
    """
    Adapts and executes learned workflows through registered NIRA tools.
    Updates workflow execution statistics upon completion.
    """

    def __init__(
        self,
        tool_executor: ToolExecutor,
        store: WorkflowStore | None = None,
    ) -> None:
        self.tool_executor = tool_executor
        self.store = store

    def adapt_step_arguments(
        self,
        arguments: dict[str, Any],
        parameters: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Substitutes parameters into argument values using {placeholder} syntax.
        """
        adapted = {}
        for key, val in arguments.items():
            if isinstance(val, str):
                new_val = val
                for p_key, p_val in parameters.items():
                    placeholder = f"{{{p_key}}}"
                    if placeholder in new_val:
                        new_val = new_val.replace(placeholder, str(p_val))
                adapted[key] = new_val
            else:
                adapted[key] = val
        return adapted

    def run_workflow(
        self,
        workflow: Workflow,
        parameters: dict[str, Any] | None = None,
    ) -> WorkflowExecutionResult:
        """
        Executes all workflow steps in order, updating stats and observing outcomes.
        """
        params = dict(parameters or {})
        step_results: list[ToolResult] = []
        completed = 0

        for step in workflow.steps:
            adapted_args = self.adapt_step_arguments(step.tool_arguments, params)

            result = self.tool_executor.execute(
                tool_name=step.tool_name,
                arguments=adapted_args,
            )

            step_results.append(result)

            if not result.success:
                workflow.run_count += 1
                workflow.last_run = datetime.now(timezone.utc)
                if self.store is not None:
                    self.store.save_workflow(workflow)

                return WorkflowExecutionResult(
                    workflow_id=workflow.workflow_id,
                    title=workflow.title,
                    success=False,
                    completed_steps=completed,
                    total_steps=len(workflow.steps),
                    step_results=step_results,
                    failed_step_index=step.step_index,
                    error=result.error or f"Step {step.step_index} failed.",
                )

            completed += 1

        # All steps succeeded
        workflow.run_count += 1
        workflow.success_count += 1
        workflow.last_run = datetime.now(timezone.utc)
        if self.store is not None:
            self.store.save_workflow(workflow)

        return WorkflowExecutionResult(
            workflow_id=workflow.workflow_id,
            title=workflow.title,
            success=True,
            completed_steps=completed,
            total_steps=len(workflow.steps),
            step_results=step_results,
        )

