import re
from dataclasses import dataclass
from urllib.parse import quote_plus

from autonomy.planning import PlanStep
from cognition.tool_selector import ToolSelector
from tools.action import Action
from tools.browser.browser import clean_search_query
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
        if step.action is not None and self.registry.has(step.action.tool_name):
            return ActionResolution(
                success=True,
                action=step.action,
            )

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

    KNOWN_SITES = {
        "youtube": "https://www.youtube.com/",
        "instagram": "https://www.instagram.com/",
        "google": "https://www.google.com/",
        "github": "https://www.github.com/",
        "reddit": "https://www.reddit.com/",
        "twitter": "https://twitter.com/",
        "x": "https://x.com/",
        "wikipedia": "https://www.wikipedia.org/",
        "facebook": "https://www.facebook.com/",
        "linkedin": "https://www.linkedin.com/",
        "netflix": "https://www.netflix.com/",
        "spotify": "https://open.spotify.com/",
        "twitch": "https://www.twitch.tv/",
        "amazon": "https://www.amazon.com/",
    }

    def _resolve_description(
        self,
        description: str,
    ) -> Action | None:
        """
        Resolve known plan-step patterns.

        This deterministic layer is intentionally small.
        """

        text = description.rstrip(".!?").strip()
        lowered = text.lower()

        if lowered in (
            "open the browser",
            "open browser",
            "open your preferred web browser",
            "open preferred web browser",
            "open preferred browser",
        ):
            return Action(
                tool_name="browser.open",
                arguments={"url": "https://www.google.com/"},
                description=description,
            )

        # 1. Direct bare domain or URL: e.g. "youtube.com", "instagram.com", "www.instagram.com"
        domain_match = re.match(
            r"^(?:https?://)?(?:www\.)?([a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)+)(?:/\S*)?$",
            text,
            flags=re.IGNORECASE,
        )
        if domain_match:
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            url = text if text.startswith(("http://", "https://")) else f"https://{text}"
            return Action(
                tool_name=tool_name,
                arguments={"url": url},
                description=description,
            )

        # 2. Enter URL/domain in address bar: e.g. "Enter 'www.instagram.com' in the browser's address bar"
        enter_match = re.search(
            r"(?:enter|type|navigate to|go to)\s+['\"]?((?:https?://)?(?:www\.)?[a-zA-Z0-9-]+\.[a-zA-Z]{2,}(?:/\S*)?)['\"]?",
            lowered,
        )
        if enter_match:
            raw_url = enter_match.group(1).strip()
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            url = raw_url if raw_url.startswith(("http://", "https://")) else f"https://{raw_url}"
            return Action(
                tool_name=tool_name,
                arguments={"url": url},
                description=description,
            )

        # 3. Known sites (YouTube, Instagram, Google, GitHub, etc.)
        site_match = re.match(
            r"^(?:please\s+)?(?:open|launch|visit|go to|navigate to|select)\s+(?:['\"]?the\s+)?(?:['\"])?([a-zA-Z0-9_.-]+)(?:['\"])?(?:\s+website)?(?:\s+(?:in|using)\s+browser\s+navigation)?$",
            lowered,
        )
        if site_match:
            site_key = site_match.group(1).lower().rstrip(".!?")
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            if site_key in self.KNOWN_SITES:
                return Action(
                    tool_name=tool_name,
                    arguments={"url": self.KNOWN_SITES[site_key]},
                    description=description,
                )
            if "." in site_key:
                url = site_key if site_key.startswith(("http://", "https://")) else f"https://{site_key}/"
                return Action(
                    tool_name=tool_name,
                    arguments={"url": url},
                    description=description,
                )

        # YouTube Search
        yt_synonyms = r"(?:youtube|yotube|youtub|yt|you\s+tube)"
        youtube_search_patterns = (
            rf"^(?:please\s+)?(?:open|launch)\s+{yt_synonyms}\s+(?:and|then|to)?\s*(?:search\s+(?:for\s+)?|find|play)?\s*(.+)$",
            rf"^(?:please\s+)?(?:open|launch)\s+{yt_synonyms}\s+search\s+(?:for\s+)?(.+)$",
            rf"^(?:please\s+)?(?:search\s+(?:on|in)\s+{yt_synonyms}\s+(?:for\s+)?)(.+)$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for|play|watch|show)\s+(.+?)\s+(?:in|on|at|from)\s+{yt_synonyms}$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|play)\s+{yt_synonyms}\s+(?:for\s+)?(.+)$",
            rf"^(?:please\s+)?(?:{yt_synonyms}\s+search\s+(?:for\s+)?)(.+)$",
        )

        for pattern in youtube_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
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

        # YouTube Search Bar Typing
        yt_searchbar_patterns = (
            rf"^(?:in\s+(?:the\s+)?{yt_synonyms}\s+search\s*bar,?\s+)(?:type|enter|input|search)\s+(?:and\s+press\s+)?(?:['\"]([^'\"]+)['\"]|(\S(?:.*\S)?))",
            rf"^(?:type|enter|input|search)\s+(?:and\s+press\s+)?(?:['\"]([^'\"]+)['\"]|(\S(?:.*\S)?))\s+(?:in|into)\s+(?:the\s+)?{yt_synonyms}\s+search\s*bar",
        )

        for pattern in yt_searchbar_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = (match.group(1) or match.group(2) or "").strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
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

        # Generic Search Bar Entry (defaults to browser.search)
        generic_searchbar_patterns = (
            r"^(?:in\s+(?:the\s+)?search\s*bar,?\s+)(?:type|enter|input|search)\s+(?:and\s+press\s+)?(?:['\"]([^'\"]+)['\"]|(\S(?:.*\S)?))",
            r"^(?:type|enter|input|search)\s+(?:and\s+press\s+)?(?:['\"]([^'\"]+)['\"]|(\S(?:.*\S)?))\s+(?:in|into)\s+(?:the\s+)?search\s*bar",
        )

        for pattern in generic_searchbar_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match and self.registry.has("browser.search"):
                raw_query = (match.group(1) or match.group(2) or "").strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
                if query:
                    return Action(
                        tool_name="browser.search",
                        arguments={"query": query},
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
                raw_query = match.group(1).strip()
                query = clean_search_query(raw_query) or raw_query
                if query:
                    return Action(
                        tool_name="browser.search",
                        arguments={"query": query},
                        description=description,
                    )

        return None