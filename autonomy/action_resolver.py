from dataclasses import dataclass
from typing import Any

from autonomy.planning import PlanStep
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
    ) -> None:
        self.registry = registry

    def resolve(
        self,
        step: PlanStep,
    ) -> ActionResolution:
        """
        Resolve a plan step into an executable action.
        """

        description = step.description.strip()

        if not description:
            return ActionResolution(
                success=False,
                error="Cannot resolve an empty plan step.",
            )

        action = self._resolve_description(
            description
        )

        if action is None:
            return ActionResolution(
                success=False,
                error=(
                    "No suitable tool could be resolved "
                    f"for step: {description}"
                ),
            )

        if not self.registry.has(action.tool_name):
            return ActionResolution(
                success=False,
                error=(
                    f"Resolved tool is not registered: "
                    f"{action.tool_name}"
                ),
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
        A cognitive resolver can replace or extend it later.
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