import difflib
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

    @staticmethod
    def extract_switch_tab_target(text: str) -> str | None:
        """Extract tab switch target if the text is a tab switch instruction."""
        if not text:
            return None
        lowered = text.strip().lower()
        if lowered in (
            "switch back",
            "switch tab",
            "go back",
            "switch to previous tab",
            "switch to prev tab",
            "previous tab",
            "prev tab",
        ):
            return "previous"
        if lowered in (
            "switch to next tab",
            "next tab",
        ):
            return "next"

        match = re.match(
            r"^(?:please\s+)?(?:switch\s+(?:back\s+)?(?:tab\s+)?(?:to\s+)?|switch\s+to\s+(?:tab\s+)?|switch\s+back\s+to\s+(?:the\s+)?(?:tab\s+)?|go\s+back\s+to\s+(?:the\s+)?(?:tab\s+)?)(?:the\s+)?(?:tab\s+)?['\"]?([a-zA-Z0-9_.-]+(?:\s+[a-zA-Z0-9_.-]+)*)?['\"]?(?:\s+tab)?$",
            lowered,
        )
        if match:
            target = (match.group(1) or "").strip().strip("'\"")
            if target.endswith(" tab"):
                target = target[:-4].strip()
            target = re.sub(
                r"\s+(?:for\s+(?:me|us)|please|pls|now)$",
                "",
                target,
                flags=re.IGNORECASE,
            ).strip()
            return target or "previous"
        return None

    def _select_deterministic_action(
        self,
        cleaned: str,
        instruction: str,
    ) -> ToolSelection | None:
        """Resolve common browser navigation and search commands."""

        text = cleaned.rstrip(".!?").strip()
        lowered = text.lower()

        # Tab Switching
        switch_target = self.extract_switch_tab_target(text)
        if switch_target is not None and self.registry.has("browser.switch_tab"):
            target_arg = int(switch_target) if switch_target.isdigit() else switch_target
            return self._build_action(
                instruction=instruction,
                tool_name="browser.switch_tab",
                arguments={"target": str(switch_target), "index": target_arg},
            )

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

        # 0. Direct Web URL retrieval and extraction: e.g. "Read and extract content from https://www.python.org/downloads/"
        url_match = re.search(r"https?://[^\s<>'\"]+", text)
        if url_match:
            raw_url = url_match.group(0).rstrip(".,;)\"'>")
            if self.registry.has("web.open_url"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="web.open_url",
                    arguments={"url": raw_url},
                )
            tool_name = (
                "browser.open"
                if self.registry.has("browser.open")
                else "browser.navigate"
            )
            return self._build_action(
                instruction=instruction,
                tool_name=tool_name,
                arguments={"url": raw_url},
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
            # Fuzzy match against known sites or desktop apps
            known_targets = (
                "google", "chrome", "chromium", "whatsapp", "youtube",
                "notepad", "calculator", "paint", "explorer", "terminal",
                "powershell", "spotify", "discord", "slack", "teams",
                "firefox", "edge", "settings", "vlc", "steam",
                "instagram", "github", "reddit", "twitter", "facebook",
            )
            all_known = list(known_sites.keys()) + list(known_targets)
            close_s = difflib.get_close_matches(site_key, all_known, n=1, cutoff=0.70)
            if close_s:
                matched_key = close_s[0]
                if matched_key in known_sites:
                    return self._build_action(
                        instruction=instruction,
                        tool_name=tool_name,
                        arguments={"url": known_sites[matched_key]},
                    )
                site_key = matched_key

            if self.registry.has("desktop.launch_app"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="desktop.launch_app",
                    arguments={"app_name": site_key},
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
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"topic": clean_topic},
                )
            if self.registry.has("browser.search"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="browser.search",
                    arguments={"query": clean_topic},
                )

        # Learning: Query Knowledge
        query_kb_match = re.match(
            r"^(?:please\s+)?(?:query\s+knowledge|check\s+knowledge|what\s+did\s+you\s+learn\s+about)\s+(.+)$",
            lowered,
        )
        if query_kb_match and self.registry.has("learning.query_knowledge"):
            topic = query_kb_match.group(1).strip().strip("'\"")
            return self._build_action(
                instruction=instruction,
                tool_name="learning.query_knowledge",
                arguments={"topic": topic},
            )

        # Flexible Website Navigation: e.g. "Visit the official website of IBM..."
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
            if target_entity in known_sites:
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"url": known_sites[target_entity]},
                )
            if "." in target_entity:
                url = target_entity if target_entity.startswith(("http://", "https://")) else f"https://{target_entity}/"
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"url": url},
                )
            if self.registry.has("browser.open"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="browser.open",
                    arguments={"url": f"https://www.{target_entity}.com/"},
                )
            if self.registry.has("browser.search"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="browser.search",
                    arguments={"query": f"{target_entity} official website"},
                )

        # Freeform web explore/visit clauses:
        explore_match = re.match(
            r"^(?:(?:please|now|just)\s+)*(?:explore|visit|read|check|browse)\s+(?:the\s+)?(.+?)(?:\s+for\s+.*)?$",
            lowered,
        )
        if explore_match:
            explore_target = explore_match.group(1).strip()
            clean_query = re.sub(r",\s*as\s+they.*$", "", explore_target, flags=re.IGNORECASE)
            clean_query = re.sub(r",\s*a\s+leading.*$", "", clean_query, flags=re.IGNORECASE)
            clean_query = re.sub(r"\s+for\s+(?:insights|more\s+information|details|updates).*$", "", clean_query, flags=re.IGNORECASE).strip()

            if clean_query in ("page", "the page", "webpage", "site", "url", "article", "screen", "main claims", "claims"):
                if self.registry.has("browser.read_page"):
                    return self._build_action(
                        instruction=instruction,
                        tool_name="browser.read_page",
                        arguments={},
                    )
                if self.registry.has("web.open_url"):
                    return self._build_action(
                        instruction=instruction,
                        tool_name="web.open_url",
                        arguments={"url": ""},
                    )

            tool_name = "web.research" if self.registry.has("web.research") else "learning.web_research"
            if self.registry.has(tool_name) and any(k in clean_query for k in ("latest", "news", "sources", "developments", "quantum", "computing", "ai", "nvidia", "report", "confirmed")):
                return self._build_action(
                    instruction=instruction,
                    tool_name=tool_name,
                    arguments={"topic": clean_query},
                )
            if self.registry.has("web.search"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="web.search",
                    arguments={"query": clean_query},
                )
            if self.registry.has("browser.search"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="browser.search",
                    arguments={"query": clean_query},
                )

        # Summary steps: e.g. "Summarise main claims"
        summary_match = re.match(
            r"^(?:(?:please|now|just)\s+)*(?:summarise|summarize|extract\s+claims|extract\s+points|explain\s+findings)(?:\s+(?:the\s+)?(?:main\s+)?(?:claims|points|findings|content|summary|details))?$",
            lowered,
        )
        if summary_match:
            if self.registry.has("browser.read_page"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="browser.read_page",
                    arguments={},
                )
            if self.registry.has("web.extract_content"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="web.extract_content",
                    arguments={"html_content": ""},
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
                if query and query.lower() in ("for me", "for us", "me", "us", "please", "pls"):
                    query = ""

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

        # Google Search
        google_search_patterns = (
            r"^(?:please\s+)?(?:in|on|at|from)\s+(?:the\s+)?google\s+(?:search(?:\s+for)?|find|look\s+up|look\s+for)\s+(.+)$",
            r"^(?:please\s+)?(?:search|find|look\s+up)\s+(?:on\s+|in\s+)?google(?:\s+for)?\s+(.+)$",
            r"^(?:please\s+)?google\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
            r"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for)\s+(.+?)\s+(?:in|on|at|from)\s+google$",
            r"^(?:please\s+)?(?:open|launch)\s+google\s+(?:and|then|to)\s+(?:search(?:\s+for)?|find|look\s+up)\s+(.+)$",
        )

        for pattern in google_search_patterns:
            match = re.match(pattern, text, flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                query = clean_search_query(raw_query) or raw_query
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
                    if self.registry.has("web.search"):
                        return self._build_action(
                            instruction=instruction,
                            tool_name="web.search",
                            arguments={"query": query},
                        )
                    if self.registry.has("browser.search"):
                        return self._build_action(
                            instruction=instruction,
                            tool_name="browser.search",
                            arguments={"query": query, "engine": "google"},
                        )
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return self._build_action(
                        instruction=instruction,
                        tool_name=tool_name,
                        arguments={"url": f"https://www.google.com/search?q={quote_plus(query)}"},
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
                        return self._build_action(
                            instruction=instruction,
                            tool_name="browser.search",
                            arguments={"query": query, "engine": "duckduckgo"},
                        )
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return self._build_action(
                        instruction=instruction,
                        tool_name=tool_name,
                        arguments={"url": f"https://duckduckgo.com/?q={quote_plus(query)}"},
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
                        return self._build_action(
                            instruction=instruction,
                            tool_name="browser.search",
                            arguments={"query": query, "engine": "bing"},
                        )
                    tool_name = (
                        "browser.open"
                        if self.registry.has("browser.open")
                        else "browser.navigate"
                    )
                    return self._build_action(
                        instruction=instruction,
                        tool_name=tool_name,
                        arguments={"url": f"https://www.bing.com/search?q={quote_plus(query)}"},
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

        # Desktop: Close App / Browser Tab
        close_match = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|bro|dude|please|pls|just|now)\s+)*(?:close|quit|exit|kill|terminate)\s+(?:['\"]?the\s+)?(?:['\"])?([a-zA-Z0-9_.-]+(?: [a-zA-Z0-9_.-]+)*)?(?:['\"])?(?:\s+(?:app|application|window|tab))?(?:\s+for\s+(?:me|us))?$",
            lowered,
        )
        if close_match:
            app_target = (close_match.group(1) or "").strip().strip("'\"")
            if app_target in ("tab", "the tab", "current tab", "browser tab", "active tab") and self.registry.has("browser.close_tab"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="browser.close_tab",
                    arguments={},
                )
            if app_target and self.registry.has("desktop.close_app"):
                known_targets = (
                    "google", "chrome", "chromium", "whatsapp", "youtube",
                    "notepad", "calculator", "paint", "explorer", "terminal",
                    "powershell", "spotify", "discord", "slack", "teams",
                    "firefox", "edge", "settings", "vlc", "steam",
                    "instagram", "github", "reddit", "twitter", "facebook",
                )
                close_t = difflib.get_close_matches(app_target.lower(), known_targets, n=1, cutoff=0.70)
                if close_t:
                    app_target = close_t[0]
                return self._build_action(
                    instruction=instruction,
                    tool_name="desktop.close_app",
                    arguments={"target": app_target},
                )

        # Desktop: List Apps
        if lowered in ("list apps", "list open apps", "list applications", "list windows", "show open windows", "show running apps", "running apps"):
            if self.registry.has("desktop.list_apps"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="desktop.list_apps",
                    arguments={},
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
                return self._build_action(
                    instruction=instruction,
                    tool_name="desktop.window_state",
                    arguments={"target": target, "state": state},
                )

        # File: List Files / Directory
        list_files_match = re.match(
            r"^(?:please\s+)?(?:list\s+files|list\s+directory|list\s+folder)(?:\s+(?:in|at|of)\s+(.+))?$",
            lowered,
        )
        if list_files_match and self.registry.has("file.list_directory"):
            path = (list_files_match.group(1) or ".").strip().strip("'\"")
            return self._build_action(
                instruction=instruction,
                tool_name="file.list_directory",
                arguments={"path": path},
            )

        # File: Read Document (Word, Excel, PDF)
        read_doc_match = re.match(
            r"^(?:please\s+)?(?:read\s+document|read\s+doc|read\s+pdf|read\s+word\s+doc(?:ument)?|read\s+excel\s+sheet)\s+['\"]?([a-zA-Z0-9_./\\:-]+)['\"]?$",
            lowered,
        )
        if read_doc_match and self.registry.has("file.read_document"):
            doc_path = read_doc_match.group(1).strip()
            return self._build_action(
                instruction=instruction,
                tool_name="file.read_document",
                arguments={"path": doc_path},
            )

        # File: Read Text / File
        read_file_match = re.match(
            r"^(?:please\s+)?(?:read\s+file|read\s+text\s+from|read)\s+['\"]?([a-zA-Z0-9_./\\:-]+\.[a-zA-Z0-9]+)['\"]?$",
            lowered,
        )
        if read_file_match:
            file_path = read_file_match.group(1).strip()
            if any(file_path.lower().endswith(ext) for ext in (".docx", ".xlsx", ".pdf")) and self.registry.has("file.read_document"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="file.read_document",
                    arguments={"path": file_path},
                )
            if self.registry.has("file.read_text"):
                return self._build_action(
                    instruction=instruction,
                    tool_name="file.read_text",
                    arguments={"path": file_path},
                )

        # File: File Info
        file_info_match = re.match(
            r"^(?:please\s+)?(?:file\s+info|get\s+file\s+info|info\s+for|inspect\s+file)\s+['\"]?([a-zA-Z0-9_./\\:-]+)['\"]?$",
            lowered,
        )
        if file_info_match and self.registry.has("file.file_info"):
            file_path = file_info_match.group(1).strip()
            return self._build_action(
                instruction=instruction,
                tool_name="file.file_info",
                arguments={"path": file_path},
            )

        # File: Delete File
        delete_file_match = re.match(
            r"^(?:please\s+)?(?:delete\s+file|remove\s+file)\s+['\"]?([a-zA-Z0-9_./\\:-]+)['\"]?$",
            lowered,
        )
        if delete_file_match and self.registry.has("file.delete_file"):
            file_path = delete_file_match.group(1).strip()
            return self._build_action(
                instruction=instruction,
                tool_name="file.delete_file",
                arguments={"path": file_path},
            )

        # Multimodal Perception (Phase 12)
        if re.match(r"^(?:please\s+)?(?:enable|grant|allow|turn\s+on)\s+screen\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.grant_access"):
            return self._build_action(instruction=instruction, tool_name="perception.grant_access", arguments={"modality": "screen"})
        if re.match(r"^(?:please\s+)?(?:disable|revoke|stop|turn\s+off)\s+screen\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.revoke_access"):
            return self._build_action(instruction=instruction, tool_name="perception.revoke_access", arguments={"modality": "screen"})
        if re.match(r"^(?:please\s+)?(?:enable|grant|allow|turn\s+on)\s+camera\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.grant_access"):
            return self._build_action(instruction=instruction, tool_name="perception.grant_access", arguments={"modality": "camera"})
        if re.match(r"^(?:please\s+)?(?:disable|revoke|stop|turn\s+off)\s+camera\s+(?:access|perception|capture)$", lowered) and self.registry.has("perception.revoke_access"):
            return self._build_action(instruction=instruction, tool_name="perception.revoke_access", arguments={"modality": "camera"})
        if re.match(r"^(?:please\s+)?(?:check|show)\s+(?:perception|screen|camera)\s+(?:status|permissions?)$", lowered) and self.registry.has("perception.status"):
            return self._build_action(instruction=instruction, tool_name="perception.status", arguments={})
        if re.match(r"^(?:please\s+)?(?:capture|take)\s+(?:a\s+)?(?:screenshot|screen\s+capture)$", lowered) and self.registry.has("perception.capture_screen"):
            return self._build_action(instruction=instruction, tool_name="perception.capture_screen", arguments={})
        if re.match(r"^(?:please\s+)?(?:read|scan|ocr|analyze|what\s+is\s+on|whats\s+on)\s+(?:my\s+|the\s+)?screen\??$", lowered) and self.registry.has("perception.read_screen"):
            return self._build_action(instruction=instruction, tool_name="perception.read_screen", arguments={"question": instruction})
        if re.match(r"^(?:please\s+)?(?:take\s+(?:a\s+)?(?:photo|picture|snapshot)|capture\s+(?:camera|webcam))$", lowered) and self.registry.has("perception.capture_camera"):
            return self._build_action(instruction=instruction, tool_name="perception.capture_camera", arguments={})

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
        if search_match and tool_name in ("browser.open", "browser.navigate"):
            raw_q = search_match.group(1).strip()
            is_info_search = any(k in raw_q.lower() for k in (
                "info", "information", "detail", "scrape", "learn", "news", "latest",
                "case", "nvidia", "nivida", "quantum", "development", "source", "facts"
            ))
            if self.registry.has("learning.web_research") and is_info_search:
                clean_t = re.sub(r"^(?:more\s+)?info(?:rmation)?\s+(?:about|on|for)\s+", "", raw_q, flags=re.IGNORECASE).strip() or raw_q
                clean_t = re.sub(r"\bnivida\b", "nvidia", clean_t, flags=re.IGNORECASE)
                tool_name = "learning.web_research"
                arguments = {"topic": clean_t}
            elif self.registry.has("browser.search"):
                tool_name = "browser.search"
                arguments = {"query": raw_q}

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
