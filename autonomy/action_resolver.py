import difflib
import re
from dataclasses import dataclass
from urllib.parse import quote_plus

from autonomy.planning import PlanStep, PlanningEngine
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

    KNOWN_APP_TARGETS = (
        "google", "chrome", "chromium", "whatsapp", "youtube",
        "notepad", "calculator", "paint", "explorer", "terminal",
        "powershell", "spotify", "discord", "slack", "teams",
        "firefox", "edge", "settings", "vlc", "steam",
        "instagram", "github", "reddit", "twitter", "facebook",
    )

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

        # Tab Switching
        switch_target = PlanningEngine._extract_switch_tab_target(text)
        if switch_target is not None and self.registry.has("browser.switch_tab"):
            target_arg = int(switch_target) if switch_target.isdigit() else switch_target
            return Action(
                tool_name="browser.switch_tab",
                arguments={"target": str(switch_target), "index": target_arg},
                description=description,
            )

        # 0. Direct Web URL retrieval and extraction: e.g. "Read and extract content from https://www.python.org/downloads/"
        # or "Open this URL, read the page, and summarise its main claims: https://www.python.org/downloads/"
        url_match = re.search(r"https?://[^\s<>'\"]+", text)
        if url_match:
            raw_url = url_match.group(0).rstrip(".,;)\"'>")
            if self.registry.has("web.open_url"):
                return Action(
                    tool_name="web.open_url",
                    arguments={"url": raw_url},
                    description=description,
                )
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            return Action(
                tool_name=tool_name,
                arguments={"url": raw_url},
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

        # 3. Known sites (YouTube, Instagram, Google, GitHub, etc.) or desktop applications
        site_match = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|bro|dude|please|pls|just|now)\s+)*(?:open|launch|start|run|visit|go to|navigate to|select)\s+(?:['\"]?the\s+)?(?:['\"])?([a-zA-Z0-9_.-]+(?:\s+[a-zA-Z0-9_.-]+)*)(?:['\"])?(?:\s+(?:website|site|app|application|page))?(?:\s+in\s+(?:a\s+)?new\s+tab)?(?:\s+for\s+(?:me|us))?(?:\s+(?:in|using)\s+browser(?:\s+navigation)?)?(?:\s+(?:please|now))?$",
            lowered,
        )
        if site_match:
            raw_target = site_match.group(1).lower().rstrip(".!?")
            cleaned_target = re.sub(
                r"\s+(?:for\s+(?:me|us)|in\s+(?:a\s+)?new\s+tab|website|site|app|application|page|please|now)$",
                "",
                raw_target,
            ).strip()
            site_key = cleaned_target or raw_target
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
            # Check for close typo matches against known sites or desktop apps
            all_known = list(self.KNOWN_SITES.keys()) + list(self.KNOWN_APP_TARGETS)
            close_s = difflib.get_close_matches(site_key, all_known, n=1, cutoff=0.70)
            if close_s:
                matched_key = close_s[0]
                if matched_key in self.KNOWN_SITES:
                    return Action(
                        tool_name=tool_name,
                        arguments={"url": self.KNOWN_SITES[matched_key]},
                        description=description,
                    )
                site_key = matched_key

            if self.registry.has("desktop.launch_app"):
                return Action(
                    tool_name="desktop.launch_app",
                    arguments={"app_name": site_key},
                    description=description,
                )

        # Learning: Web Research
        research_match = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:research|web\s+research|learn\s+about|do\s+research\s+on|gather\s+info(?:rmation)?\s+(?:on|about)?|find\s+info(?:rmation)?\s+(?:on|about)?|look\s+up\s+info(?:rmation)?\s+(?:on|about)?|find\s+sources\s+(?:on|about|for|explaining)|find\s+(?:\w+\s+)?(?:reliable\s+)?sources\s+(?:on|about|for|explaining)|ch?eck\s+online(?:\s+(?:and|to)\s+(?:scrape|find|gather|get))?(?:\s+(?:more\s+)?(?:info|information))?(?:\s+for|\s+about|\s+on)?|scrape(?:\s+more)?\s+info(?:rmation)?\s+(?:on|about|for)|scrape(?:\s+the)?\s+web\s+(?:for|about|on)|scrape\s+online(?:\s+for|\s+about)?)\s+(.+)$",
            lowered,
        )
        if research_match:
            raw_topic = research_match.group(1).strip().strip("'\"")
            clean_topic = re.sub(r"[\.!?]+$", "", raw_topic).strip()
            clean_topic = re.sub(r"\bnivida\b", "nvidia", clean_topic, flags=re.IGNORECASE)
            tool_name = "web.research" if self.registry.has("web.research") else "learning.web_research"
            if self.registry.has(tool_name):
                return Action(
                    tool_name=tool_name,
                    arguments={"topic": clean_topic},
                    description=description,
                )
            if self.registry.has("browser.search"):
                return Action(
                    tool_name="browser.search",
                    arguments={"query": clean_topic},
                    description=description,
                )

        # Flexible Website Navigation: e.g. "Visit the official website of IBM, a leading provider..."
        visit_website_match = re.match(
            r"^(?:(?:please|now|just)\s+)*(?:visit|explore|go\s+to|navigate\s+to|open|check)\s+(?:the\s+)?(?:official\s+)?(?:website|site|page|portal)\s+(?:of\s+|for\s+)?['\"]?([a-zA-Z0-9_.-]+)['\"]?(?:[,\s].*)?$",
            lowered,
        )
        if visit_website_match:
            target_entity = visit_website_match.group(1).lower().strip()
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            if target_entity in self.KNOWN_SITES:
                return Action(
                    tool_name=tool_name,
                    arguments={"url": self.KNOWN_SITES[target_entity]},
                    description=description,
                )
            if "." in target_entity:
                url = target_entity if target_entity.startswith(("http://", "https://")) else f"https://{target_entity}/"
                return Action(
                    tool_name=tool_name,
                    arguments={"url": url},
                    description=description,
                )
            if self.registry.has("browser.open"):
                return Action(
                    tool_name="browser.open",
                    arguments={"url": f"https://www.{target_entity}.com/"},
                    description=description,
                )
            if self.registry.has("browser.search"):
                return Action(
                    tool_name="browser.search",
                    arguments={"query": f"{target_entity} official website"},
                    description=description,
                )

        # Freeform web explore/visit clauses:
        # e.g. "Explore the Quantum Computing section on the website of Google's AI Hub for insights."
        # e.g. "Visit the latest AI news from top tech websites like TechCrunch and Wired, as they often have the most recent developments and updates."
        explore_match = re.match(
            r"^(?:(?:please|now|just)\s+)*(?:explore|visit|read|check|browse)\s+(?:the\s+)?(.+?)(?:\s+for\s+.*)?$",
            lowered,
        )
        if explore_match:
            explore_target = explore_match.group(1).strip()
            clean_query = re.sub(r",\s*as\s+they.*$", "", explore_target, flags=re.IGNORECASE)
            clean_query = re.sub(r",\s*a\s+leading.*$", "", clean_query, flags=re.IGNORECASE)
            clean_query = re.sub(r"\s+for\s+(?:insights|more\s+information|details|updates).*$", "", clean_query, flags=re.IGNORECASE).strip()

            # NEVER map "page", "the page", "webpage", "article" to browser.search!
            if clean_query in ("page", "the page", "webpage", "site", "url", "article", "screen", "main claims", "claims"):
                if self.registry.has("browser.read_page"):
                    return Action(
                        tool_name="browser.read_page",
                        arguments={},
                        description=description,
                    )
                if self.registry.has("web.open_url"):
                    return Action(
                        tool_name="web.open_url",
                        arguments={"url": ""},
                        description=description,
                    )

            tool_name = "web.research" if self.registry.has("web.research") else "learning.web_research"
            if self.registry.has(tool_name) and any(k in clean_query for k in ("latest", "news", "sources", "developments", "quantum", "computing", "ai", "nvidia", "report", "confirmed")):
                return Action(
                    tool_name=tool_name,
                    arguments={"topic": clean_query},
                    description=description,
                )
            if self.registry.has("web.search"):
                return Action(
                    tool_name="web.search",
                    arguments={"query": clean_query},
                    description=description,
                )
            if self.registry.has("browser.search"):
                return Action(
                    tool_name="browser.search",
                    arguments={"query": clean_query},
                    description=description,
                )

        # Summary steps: e.g. "Summarise main claims", "Summarise the findings", "Extract key points"
        summary_match = re.match(
            r"^(?:(?:please|now|just)\s+)*(?:summarise|summarize|extract\s+claims|extract\s+points|explain\s+findings)(?:\s+(?:the\s+)?(?:main\s+)?(?:claims|points|findings|content|summary|details))?$",
            lowered,
        )
        if summary_match:
            if self.registry.has("browser.read_page"):
                return Action(
                    tool_name="browser.read_page",
                    arguments={},
                    description=description,
                )
            if self.registry.has("web.extract_content"):
                return Action(
                    tool_name="web.extract_content",
                    arguments={"html_content": ""},
                    description=description,
                )

        # YouTube Search
        yt_synonyms = r"(?:youtube|yotube|youtub|yt|you\s+tube)"
        youtube_search_patterns = (
            rf"^(?:please\s+)?(?:open|launch)\s+{yt_synonyms}\s+(?:and|then|to)\s+(?:search(?:\s+for)?|find|play|watch|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:open|launch)\s+{yt_synonyms}\s+(?:search(?:\s+for)?|find|play|watch|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:in|on|at|from)\s+{yt_synonyms}\s+(?:search(?:\s+for)?|find|play|watch|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:search\s+(?:on|in)\s+{yt_synonyms}(?:\s+for)?\s+)(.+)$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for|play|watch|show)\s+(.+?)\s+(?:in|on|at|from)\s+{yt_synonyms}$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|play)\s+{yt_synonyms}(?:\s+for)?\s+(.+)$",
            rf"^(?:please\s+)?(?:{yt_synonyms}\s+search(?:\s+for)?\s+)(.+)$",
        )

        for pattern in youtube_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                query = clean_search_query(raw_query)
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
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
        google_synonyms = r"(?:google|googel|googl|gogel)"
        google_open_patterns = (
            rf"^(?:please\s+)?(?:open|launch|visit|go to|navigate to|select)\s+(?:['\"]?the\s+)?(?:['\"])?{google_synonyms}(?:['\"])?(?:\s+website)?(?:\s+(?:in|using)\s+browser\s+navigation)?$",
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

        # Google Search
        google_search_patterns = (
            rf"^(?:please\s+)?(?:in|on|at|from)\s+(?:the\s+)?{google_synonyms}\s+(?:search(?:\s+for)?|find|look\s+up|look\s+for)\s+(.+)$",
            rf"^(?:please\s+)?(?:search|find|look\s+up)\s+(?:on\s+|in\s+)?{google_synonyms}(?:\s+for)?\s+(.+)$",
            rf"^(?:please\s+)?{google_synonyms}\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for)\s+(.+?)\s+(?:in|on|at|from)\s+{google_synonyms}$",
            rf"^(?:please\s+)?(?:open|launch)\s+{google_synonyms}\s+(?:and|then|to)\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
        )

        for pattern in google_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
                    if self.registry.has("web.search"):
                        return Action(
                            tool_name="web.search",
                            arguments={"query": query},
                            description=description,
                        )
                    if self.registry.has("browser.search"):
                        return Action(
                            tool_name="browser.search",
                            arguments={"query": query, "engine": "google"},
                            description=description,
                        )
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return Action(
                        tool_name=tool_name,
                        arguments={"url": f"https://www.google.com/search?q={quote_plus(query)}"},
                        description=description,
                    )

        # DuckDuckGo Search
        ddg_synonyms = r"(?:duckduckgo|duck\s+duck\s+go|ddg)"
        ddg_search_patterns = (
            rf"^(?:please\s+)?(?:search|find|look\s+up)\s+(?:on\s+|in\s+|with\s+)?{ddg_synonyms}(?:\s+for)?\s+(.+)$",
            rf"^(?:please\s+)?{ddg_synonyms}\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for)\s+(.+?)\s+(?:in|on|at|from|with)\s+{ddg_synonyms}$",
            rf"^(?:please\s+)?(?:in|on|at|from|with)\s+{ddg_synonyms}\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:open|launch)\s+{ddg_synonyms}\s+(?:and|then|to)\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
        )
        for pattern in ddg_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
                    if self.registry.has("browser.search"):
                        return Action(
                            tool_name="browser.search",
                            arguments={"query": query, "engine": "duckduckgo"},
                            description=description,
                        )
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return Action(
                        tool_name=tool_name,
                        arguments={"url": f"https://duckduckgo.com/?q={quote_plus(query)}"},
                        description=description,
                    )

        # Bing Search
        bing_synonyms = r"(?:bing)"
        bing_search_patterns = (
            rf"^(?:please\s+)?(?:search|find|look\s+up)\s+(?:on\s+|in\s+|with\s+)?{bing_synonyms}(?:\s+for)?\s+(.+)$",
            rf"^(?:please\s+)?{bing_synonyms}\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for)\s+(.+?)\s+(?:in|on|at|from|with)\s+{bing_synonyms}$",
            rf"^(?:please\s+)?(?:in|on|at|from|with)\s+{bing_synonyms}\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:open|launch)\s+{bing_synonyms}\s+(?:and|then|to)\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
        )
        for pattern in bing_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
                    if self.registry.has("browser.search"):
                        return Action(
                            tool_name="browser.search",
                            arguments={"query": query, "engine": "bing"},
                            description=description,
                        )
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return Action(
                        tool_name=tool_name,
                        arguments={"url": f"https://www.bing.com/search?q={quote_plus(query)}"},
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
            r"^(?:please\s+)?search\s+for\s+(.+)$",
            r"^(?:please\s+)?search\s+(.+)$",
            r"^(?:please\s+)?find\s+(.+)$",
        )

        for pattern in search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip()
                query = clean_search_query(raw_query) or raw_query
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
                    is_info_search = any(k in query.lower() for k in (
                        "info", "information", "detail", "scrape", "learn", "news", "latest",
                        "case", "nvidia", "nivida", "quantum", "development", "source", "facts",
                        "who", "what", "how", "why", "happened", "happening"
                    ))
                    tool_name = "web.research" if self.registry.has("web.research") else "learning.web_research"
                    if self.registry.has(tool_name) and is_info_search:
                        clean_topic = re.sub(r"^(?:more\s+)?info(?:rmation)?\s+(?:about|on|for)\s+", "", query, flags=re.IGNORECASE).strip() or query
                        clean_topic = re.sub(r"\bnivida\b", "nvidia", clean_topic, flags=re.IGNORECASE)
                        return Action(
                            tool_name=tool_name,
                            arguments={"topic": clean_topic},
                            description=description,
                        )
                    if self.registry.has("browser.search"):
                        return Action(
                            tool_name="browser.search",
                            arguments={"query": query},
                            description=description,
                        )

        # Desktop: Close App / Browser Tab
        close_match = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|bro|dude|please|pls|just|now)\s+)*(?:close|quit|exit|kill|terminate)\s+(?:['\"]?the\s+)?(?:['\"])?([a-zA-Z0-9_.-]+(?: [a-zA-Z0-9_.-]+)*)?(?:['\"])?(?:\s+(?:app|application|window|tab))?(?:\s+for\s+(?:me|us))?$",
            lowered,
        )
        if close_match:
            app_target = (close_match.group(1) or "").strip().strip("'\"")
            if app_target in ("tab", "the tab", "current tab", "browser tab", "active tab") and self.registry.has("browser.close_tab"):
                return Action(
                    tool_name="browser.close_tab",
                    arguments={},
                    description=description,
                )
            if app_target and self.registry.has("desktop.close_app"):
                close_t = difflib.get_close_matches(app_target.lower(), self.KNOWN_APP_TARGETS, n=1, cutoff=0.70)
                if close_t:
                    app_target = close_t[0]
                return Action(
                    tool_name="desktop.close_app",
                    arguments={"target": app_target},
                    description=description,
                )

        # Desktop: List Apps
        if lowered in ("list apps", "list open apps", "list applications", "list windows", "show open windows", "show running apps", "running apps"):
            if self.registry.has("desktop.list_apps"):
                return Action(
                    tool_name="desktop.list_apps",
                    arguments={},
                    description=description,
                )

        # Desktop: Window State (minimize, maximize, restore)
        window_state_match = re.match(
            r"^(?:please\s+)?(minimize|maximize|restore)\s+(?:['\"]?the\s+)?(?:['\"])?([a-zA-Z0-9_.-]+(?: [a-zA-Z0-9_.-]+)*)?(?:['\"])?(?:\s+(?:app|application|window))?$",
            lowered,
        )
        if window_state_match and self.registry.has("desktop.window_state"):
            state = window_state_match.group(1).lower()
            target = (window_state_match.group(2) or "").strip().strip("'\"")
            if target:
                return Action(
                    tool_name="desktop.window_state",
                    arguments={"target": target, "state": state},
                    description=description,
                )

        # File: List Files / Directory
        list_files_match = re.match(
            r"^(?:please\s+)?(?:list\s+files|list\s+directory|list\s+folder)(?:\s+(?:in|at|of)\s+(.+))?$",
            lowered,
        )
        if list_files_match and self.registry.has("file.list_directory"):
            path = (list_files_match.group(1) or ".").strip().strip("'\"")
            return Action(
                tool_name="file.list_directory",
                arguments={"path": path},
                description=description,
            )

        # File: Read Document (Word, Excel, PDF)
        read_doc_match = re.match(
            r"^(?:please\s+)?(?:read\s+document|read\s+doc|read\s+pdf|read\s+word\s+doc(?:ument)?|read\s+excel\s+sheet)\s+['\"]?([a-zA-Z0-9_./\\:-]+)['\"]?$",
            lowered,
        )
        if read_doc_match and self.registry.has("file.read_document"):
            doc_path = read_doc_match.group(1).strip()
            return Action(
                tool_name="file.read_document",
                arguments={"path": doc_path},
                description=description,
            )

        # File: Read Text / File
        read_file_match = re.match(
            r"^(?:please\s+)?(?:read\s+file|read\s+text\s+from|read)\s+['\"]?([a-zA-Z0-9_./\\:-]+\.[a-zA-Z0-9]+)['\"]?$",
            lowered,
        )
        if read_file_match:
            file_path = read_file_match.group(1).strip()
            if any(file_path.lower().endswith(ext) for ext in (".docx", ".xlsx", ".pdf")) and self.registry.has("file.read_document"):
                return Action(
                    tool_name="file.read_document",
                    arguments={"path": file_path},
                    description=description,
                )
            if self.registry.has("file.read_text"):
                return Action(
                    tool_name="file.read_text",
                    arguments={"path": file_path},
                    description=description,
                )

        # File: File Info
        file_info_match = re.match(
            r"^(?:please\s+)?(?:file\s+info|get\s+file\s+info|info\s+for|inspect\s+file)\s+['\"]?([a-zA-Z0-9_./\\:-]+)['\"]?$",
            lowered,
        )
        if file_info_match and self.registry.has("file.file_info"):
            file_path = file_info_match.group(1).strip()
            return Action(
                tool_name="file.file_info",
                arguments={"path": file_path},
                description=description,
            )

        # File: Delete File
        delete_file_match = re.match(
            r"^(?:please\s+)?(?:delete\s+file|remove\s+file)\s+['\"]?([a-zA-Z0-9_./\\:-]+)['\"]?$",
            lowered,
        )
        if delete_file_match and self.registry.has("file.delete_file"):
            file_path = delete_file_match.group(1).strip()
            return Action(
                tool_name="file.delete_file",
                arguments={"path": file_path},
                description=description,
            )

        # Multimodal Perception (Phase 12)
        if re.match(r"^(?:please\s+)?(?:enable|grant|allow|turn\s+on)\s+screen\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.grant_access"):
            return Action(tool_name="perception.grant_access", arguments={"modality": "screen"}, description=description)
        if re.match(r"^(?:please\s+)?(?:disable|revoke|stop|turn\s+off)\s+screen\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.revoke_access"):
            return Action(tool_name="perception.revoke_access", arguments={"modality": "screen"}, description=description)
        if re.match(r"^(?:please\s+)?(?:enable|grant|allow|turn\s+on)\s+camera\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.grant_access"):
            return Action(tool_name="perception.grant_access", arguments={"modality": "camera"}, description=description)
        if re.match(r"^(?:please\s+)?(?:disable|revoke|stop|turn\s+off)\s+camera\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.revoke_access"):
            return Action(tool_name="perception.revoke_access", arguments={"modality": "camera"}, description=description)
        if re.match(r"^(?:please\s+)?(?:check|show)\s+(?:perception|screen|camera)\s+(?:status|permissions?)$", lowered) and self.registry.has("perception.status"):
            return Action(tool_name="perception.status", arguments={}, description=description)
        if re.match(r"^(?:please\s+)?(?:capture|take)\s+(?:a\s+)?(?:screenshot|screen\s+capture)$", lowered) and self.registry.has("perception.capture_screen"):
            return Action(tool_name="perception.capture_screen", arguments={}, description=description)
        if re.match(r"^(?:please\s+)?(?:read|scan|ocr|analyze|what\s+is\s+on|whats\s+on)\s+(?:my\s+|the\s+)?screen\??$", lowered) and self.registry.has("perception.read_screen"):
            return Action(tool_name="perception.read_screen", arguments={"question": description}, description=description)
        if re.match(r"^(?:please\s+)?(?:take\s+(?:a\s+)?(?:photo|picture|snapshot)|capture\s+(?:camera|webcam))$", lowered) and self.registry.has("perception.capture_camera"):
            return Action(tool_name="perception.capture_camera", arguments={}, description=description)

        # Fallback for search or research phrases that didn't hit strict patterns
        words_set = set(re.findall(r"\w+", lowered))
        if words_set.intersection({"research", "learn", "sources", "scrape"}):
            tool_name = "web.research" if self.registry.has("web.research") else "learning.web_research"
            if self.registry.has(tool_name):
                return Action(
                    tool_name=tool_name,
                    arguments={"topic": text},
                    description=description,
                )
        if words_set.intersection({"search", "find", "explore", "visit", "browse", "website"}):
            if self.registry.has("browser.search"):
                return Action(
                    tool_name="browser.search",
                    arguments={"query": text},
                    description=description,
                )

        return None