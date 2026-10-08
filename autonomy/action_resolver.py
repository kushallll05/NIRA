from dataclasses import dataclass

from autonomy.planning import PlanStep
from cognition.tool_selector import ToolSelector
from tools.action import Action
from tools.registry import ToolRegistry


@dataclass
class ActionResolution:
    """
    Result of resolving a plan step into a tool action.
    """

    success: bool
    action: Action | None = None
    error: str | None = None


class ActionResolver:
    """
    Resolves plan steps into structured tool actions.

    The resolver only creates candidate actions.
    It does not execute them.
    """

    def __init__(
        self,
        registry: ToolRegistry,
        tool_selector: ToolSelector | None = None,
    ) -> None:
        self.registry = registry
        self.tool_selector = tool_selector

    def resolve(self, step: PlanStep) -> ActionResolution:
        description = step.description.strip()

        if not description:
            return ActionResolution(
                success=False,
                error="Cannot resolve an empty plan step.",
            )

        # Use the LLM-based selector when available.
        if self.tool_selector is not None:
            selection = self.tool_selector.select(description)

            if not selection.success or selection.action is None:
                return ActionResolution(
                    success=False,
                    error=selection.error or "Tool selection failed.",
                )

            action = selection.action

            if not self.registry.has(action.tool_name):
                return ActionResolution(
                    success=False,
                    error=f"Resolved tool is not registered: {action.tool_name}",
                )

            step.attach_action(action)

            return ActionResolution(
                success=True,
                action=action,
            )

        # Deterministic fallback for tests and environments
        # where no ToolSelector is configured.
        action = self._resolve_description(description)

        if action is None:
            return ActionResolution(
                success=False,
                error=f"No suitable tool could be resolved for step: {description}",
            )

        if not self.registry.has(action.tool_name):
            return ActionResolution(
                success=False,
                error=f"Resolved tool is not registered: {action.tool_name}",
            )

        step.attach_action(action)

        return ActionResolution(
            success=True,
            action=action,
        )

    def _resolve_description(
        self,
        description: str,
    ) -> Action | None:
        """
        Resolve known plan-step patterns.

        This deterministic layer is intentionally small.
        """

        lowered = description.lower()

        if lowered == "open the browser":
            return Action(
                tool_name="test.browser_open",
                description=description,
            )

        if lowered.startswith("search for "):
            query = description[len("search for "):].strip()

            if not query:
                return None

            return Action(
                tool_name="test.browser_search",
                arguments={
                    "query": query,
                },
                description=description,
            )

        return None