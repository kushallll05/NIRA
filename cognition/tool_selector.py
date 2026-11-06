
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote_plus

from cognition.model import LanguageModel
from tools.action import Action
from tools.browser.browser import clean_search_query
from tools.registry import ToolRegistry


@dataclass
class ToolSelection:
    success: bool
    action: Action | None = None
    error: str | None = None


class ToolSelector:
    """
    Converts intended actions into structured tool actions.

    Uses deterministic routing for predictable browser commands
    and the language model for other tool selections.
    """

    def __init__(
        self,
        model: LanguageModel,
        registry: ToolRegistry,
    ) -> None:
        self.model = model
        self.registry = registry

    def select(self, instruction: str) -> ToolSelection:
        cleaned = re.sub(r"^[\W_]+", "", instruction.strip())
        if not cleaned:
            return ToolSelection(
                success=False,
                error="Instruction cannot be empty.",
            )

        deterministic = self._select_deterministic_action(cleaned, instruction)

        if deterministic is not None:
            return deterministic

        prompt = self._build_prompt(instruction)

        response = self.model.generate(
            prompt=prompt,
            system_prompt=self._system_prompt(),
        )

        return self._parse_response(
            instruction=instruction,
            response=response,
        )

    def _select_youtube_action(
        self,
        instruction: str,
    ) -> ToolSelection | None:
        """Resolve common YouTube commands without model generation."""
        cleaned = re.sub(r"^[\W_]+", "", instruction.strip())
        return self._select_deterministic_action(cleaned, instruction)

    def _select_deterministic_action(
        self,
        cleaned: str,
        instruction: str,
    ) -> ToolSelection | None:
        """Resolve common browser navigation and search commands."""

        text = cleaned.rstrip(".!?").strip()
        lowered = text.lower()

        known_sites = {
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
            return self._build_action(
                instruction=instruction,
                tool_name=tool_name,
                arguments={"url": url},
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
            return self._build_action(
                instruction=instruction,
                tool_name=tool_name,
                arguments={"url": url},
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
            if site_key in known_sites:
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"url": known_sites[site_key]},
                )
            if "." in site_key:
                url = site_key if site_key.startswith(("http://", "https://")) else f"https://{site_key}/"
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"url": url},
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

                if not query:
                    return ToolSelection(
                        success=False,
                        error="YouTube search query cannot be empty.",
                    )

                url = (
                    "https://www.youtube.com/results?search_query="
                    + quote_plus(query)
                )

                tool_name = (
                    "browser.open"
                    if self.registry.has("browser.open")
                    else "browser.navigate"
                )
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"url": url},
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
                if not query:
                    return ToolSelection(
                        success=False,
                        error="YouTube search query cannot be empty.",
                    )

                url = (
                    "https://www.youtube.com/results?search_query="
                    + quote_plus(query)
                )

                tool_name = (
                    "browser.open"
                    if self.registry.has("browser.open")
                    else "browser.navigate"
                )
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"url": url},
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
            return self._build_action(
                instruction=instruction,
                tool_name=tool_name,
                arguments={
                    "url": "https://www.google.com/",
                },
            )

        # Direct URL Navigation
        url_match = re.match(
            r"^(?:please\s+)?(?:open|launch|visit|go to|navigate to)\s+(https?://\S+)$",
            text,
            flags=re.IGNORECASE,
        )
        if url_match:
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            return self._build_action(
                instruction=instruction,
                tool_name=tool_name,
                arguments={"url": url_match.group(1)},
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
                    return self._build_action(
                        instruction=instruction,
                        tool_name="browser.search",
                        arguments={"query": query},
                    )

        return None

    def _build_action(
        self,
        instruction: str,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> ToolSelection:
        """Validate and construct a tool action."""

        if not self.registry.has(tool_name):
            return ToolSelection(
                success=False,
                error=f"Required tool is not registered: {tool_name}",
            )

        argument_error = self._validate_arguments(
            tool_name,
            arguments,
        )

        if argument_error:
            return ToolSelection(
                success=False,
                error=argument_error,
            )

        return ToolSelection(
            success=True,
            action=Action(
                tool_name=tool_name,
                arguments=arguments,
                description=instruction,
            ),
        )

    def _build_prompt(self, instruction: str) -> str:
        tools = self.registry.capabilities()

        return (
            "Select the best tool for the instruction.\n\n"
            f"Instruction: {instruction}\n\n"
            f"Available tools:\n{json.dumps(tools, indent=2)}\n\n"
            "Return ONLY valid JSON:\n"
            '{"tool_name": "tool.name", "arguments": {}}'
        )

    def _parse_response(
        self,
        instruction: str,
        response: str,
    ) -> ToolSelection:
        try:
            data = json.loads(response)
        except (json.JSONDecodeError, TypeError):
            return ToolSelection(
                success=False,
                error="Tool selector returned invalid JSON.",
            )

        if not isinstance(data, dict):
            return ToolSelection(
                success=False,
                error="Tool selector response must be a JSON object.",
            )

        tool_name = data.get("tool_name")
        arguments = data.get("arguments", {})

        if not isinstance(tool_name, str) or not tool_name.strip():
            return ToolSelection(
                success=False,
                error="Tool selector did not provide a valid tool name.",
            )

        if not isinstance(arguments, dict):
            return ToolSelection(
                success=False,
                error="Tool arguments must be an object.",
            )

        # Do not navigate to unrelated websites when asked to search
        search_match = re.match(
            r"^(?:please\s+)?search\s+(?:the\s+web\s+)?for\s+(.+)$",
            instruction.strip(),
            flags=re.IGNORECASE,
        )
        if (
            search_match
            and tool_name in ("browser.open", "browser.navigate")
            and self.registry.has("browser.search")
        ):
            tool_name = "browser.search"
            arguments = {"query": search_match.group(1).strip()}

        if not self.registry.has(tool_name):
            return ToolSelection(
                success=False,
                error=f"Selected tool is not registered: {tool_name}",
            )

        argument_error = self._validate_arguments(
            tool_name=tool_name,
            arguments=arguments,
        )

        if argument_error is not None:
            return ToolSelection(
                success=False,
                error=argument_error,
            )

        return ToolSelection(
            success=True,
            action=Action(
                tool_name=tool_name,
                arguments=arguments,
                description=instruction,
            ),
        )

    def _validate_arguments(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> str | None:
        tool = self.registry.get(tool_name)

        if tool is None:
            return f"Selected tool is not registered: {tool_name}"

        for argument_name, argument_type in tool.argument_schema.items():
            if argument_name not in arguments:
                if argument_name in tool.optional_arguments:
                    continue

                return (
                    f"{tool_name} requires argument "
                    f"'{argument_name}'."
                )

            value = arguments[argument_name]

            if argument_type == "string":
                if not isinstance(value, str) or not value.strip():
                    return (
                        f"{tool_name} requires a non-empty "
                        f"string '{argument_name}'."
                    )

            if argument_type == "integer":
                if isinstance(value, bool) or not isinstance(value, int):
                    return (
                        f"{tool_name} requires an integer "
                        f"'{argument_name}'."
                    )

        return None

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are Nira's tool selection component. "
            "Choose only from the provided tools. "
            "Never invent tool names. "
            "Never execute tools. "
            "Never include shell commands, credentials, "
            "or unrestricted privileged operations."
        )
