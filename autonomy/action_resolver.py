import re
from dataclasses import dataclass
from urllib.parse import quote_plus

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
        cleaned = re.sub(r"^[\W_]+", "", description)

        if not cleaned:
            return ActionResolution(
                success=False,
                error="Cannot resolve an empty plan step.",
            )

        # Use the selector when available.
        if self.tool_selector is not None:
            selection = self.tool_selector.select(description)
            if not selection.success and description != cleaned:
                selection = self.tool_selector.select(cleaned)

            if selection.success and selection.action is not None:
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

        # Fallback to deterministic resolution.
        action = self._resolve_description(cleaned)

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

        text = description.rstrip(".!?")
        lowered = text.lower()

        if lowered in ("open the browser", "open browser"):
            return Action(
                tool_name="browser.open",
                description=description,
            )

        # YouTube Navigation
        youtube_open_patterns = (
            r"^(?:please\s+)?(?:open|launch|visit|go to|navigate to|select)\s+(?:['\"]?the\s+)?(?:['\"])?youtube(?:['\"])?(?:\s+website)?(?:\s+(?:in|using)\s+browser\s+navigation)?$",
        )

        if any(re.match(pattern, lowered) for pattern in youtube_open_patterns):
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            return Action(
                tool_name=tool_name,
                arguments={"url": "https://www.youtube.com/"},
                description=description,
            )

        # YouTube Search
        youtube_search_patterns = (
            r"^(?:please\s+)?search\s+(?:on\s+)?youtube\s+for\s+(.+)$",
            r"^(?:please\s+)?search\s+(?:for\s+)?(.+?)\s+on\s+youtube$",
            r"^(?:please\s+)?find\s+(.+?)\s+on\s+youtube$",
            r"^(?:please\s+)?(?:youtube\s+search\s+(?:for\s+)?|search\s+youtube\s+(?:for\s+)?)(.+)$",
            r"^(?:please\s+)?open\s+youtube\s+(?:and|then)\s+search\s+(?:for\s+)?(.+)$",
            r"^(?:please\s+)?open\s+youtube\s+search\s+(?:for\s+)?(.+)$",
        )

        for pattern in youtube_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                query = match.group(1).strip()
                if query:
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return Action(
                        tool_name=tool_name,
                        arguments={
                            "url": (
                                "https://www.youtube.com/results?search_query="
                                + quote_plus(query)
                            )
                        },
                        description=description,
                    )

        # Google Navigation
        google_open_patterns = (
            r"^(?:please\s+)?(?:open|launch|visit|go to|navigate to|select)\s+(?:['\"]?the\s+)?(?:['\"])?google(?:['\"])?(?:\s+website)?(?:\s+(?:in|using)\s+browser\s+navigation)?$",
        )

        if any(re.match(pattern, lowered) for pattern in google_open_patterns):
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            return Action(
                tool_name=tool_name,
                arguments={"url": "https://www.google.com/"},
                description=description,
            )

        # General Search
        search_patterns = (
            r"^(?:please\s+)?search\s+(?:the\s+web\s+)?for\s+(.+)$",
            r"^(?:please\s+)?search\s+google\s+for\s+(.+)$",
            r"^(?:please\s+)?search\s+(?:on\s+)?google\s+(.+)$",
        )

        for pattern in search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match and self.registry.has("browser.search"):
                query = match.group(1).strip()
                if query:
                    return Action(
                        tool_name="browser.search",
                        arguments={"query": query},
                        description=description,
                    )

        return None