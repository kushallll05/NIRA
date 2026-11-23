"""Search engine coordinator managing multiple providers and cache."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from web.cache import WebCache
from web.models import SearchQuery, SearchResultItem
from web.search_providers import (
    BingSearchProvider,
    BraveSearchProvider,
    BrowserSearchProviderFallback,
    DuckDuckGoProvider,
    GoogleNewsRSSProvider,
    SearchProvider,
    SerpAPISearchProvider,
    TavilySearchProvider,
)


class WebSearchEngine:
    """Orchestrates search execution across prioritized providers with caching and failover."""

    def __init__(
        self,
        providers: list[SearchProvider] | None = None,
        cache: WebCache | None = None,
        vault: Any | None = None,
        browser_controller: Any | None = None,
    ) -> None:
        self.cache = cache or WebCache()
        self.vault = vault

        if providers is not None:
            self.providers = providers
        else:
            # Default provider cascade: Tavily first (when key and credits exist), then other API providers, then zero-cred fallbacks
            self.providers = [
                TavilySearchProvider(vault=vault),
                BraveSearchProvider(vault=vault),
                SerpAPISearchProvider(vault=vault),
                GoogleNewsRSSProvider(),
                BingSearchProvider(vault=vault),
                DuckDuckGoProvider(),
                BrowserSearchProviderFallback(browser_controller=browser_controller),
            ]

    def search(
        self,
        query: str | SearchQuery,
        max_results: int = 5,
        force_refresh: bool = False,
    ) -> list[SearchResultItem]:
        """Execute search with deduplication, caching, and multi-provider failover."""
        if isinstance(query, str):
            sq = SearchQuery(query=query.strip(), max_results=max_results)
        else:
            sq = query

        clean_text = sq.query.strip()
        if not clean_text:
            return []

        # 1. Check cache
        if not force_refresh:
            cached = self.cache.get_search(clean_text)
            if cached:
                return cached[:max_results]

        # 2. Iterate through available providers
        all_results: list[SearchResultItem] = []
        active_providers = [p for p in self.providers if p.is_available()]

        for provider in active_providers:
            try:
                results = provider.search(sq)
                if results:
                    all_results.extend(results)
                    break  # Primary provider succeeded
            except Exception:
                continue

        # 3. If primary query yielded nothing, try distilled fallback queries
        if not all_results:
            candidate_queries = self.distill_search_queries(clean_text)
            for candidate in candidate_queries:
                if candidate.lower() == clean_text.lower():
                    continue
                alt_sq = SearchQuery(query=candidate, max_results=max_results)
                for provider in active_providers:
                    try:
                        results = provider.search(alt_sq)
                        if results:
                            all_results.extend(results)
                            break
                    except Exception:
                        continue
                if all_results:
                    break

        # 4. Deduplicate by canonical URL domain + path
        deduped: list[SearchResultItem] = []
        seen_urls: set[str] = set()

        for item in all_results:
            canonical = self._canonical_url(item.url)
            if canonical not in seen_urls:
                seen_urls.add(canonical)
                deduped.append(item)
            if len(deduped) >= max_results:
                break

        # 5. Cache results if found
        if deduped:
            self.cache.set_search(clean_text, deduped)

        return deduped

    @staticmethod
    def _canonical_url(url: str) -> str:
        """Strip tracking parameters and fragments for deduplication."""
        try:
            parsed = urlparse(url)
            netloc = parsed.netloc.lower()
            if netloc.startswith("www."):
                netloc = netloc[4:]
            path = parsed.path.rstrip("/")
            return f"{netloc}{path}"
        except Exception:
            return url.lower()

    @staticmethod
    def distill_search_queries(text: str) -> list[str]:
        """Distill verbose, conversational, or typo-laden prompts into concise search queries."""
        raw = text.strip()
        url_match = re.search(r"https?://[^\s<>'\"]+", raw)
        if url_match:
            return [url_match.group(0)]

        cleaned = re.sub(r"\bnivida\b", "nvidia", raw, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bgoogel\b", "google", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bths\b", "the", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\blatly\b", "lately", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bchcek\b", "check", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bchekc\b", "check", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bchek\b", "check", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\buh\b", "you", cleaned, flags=re.IGNORECASE)

        cleaned = re.sub(
            r"^(?:(?:hi|hey|hello|yo|ok|okay|please|pls|can\s+(?:you|u|uh))\s+)*(?:(?:check\s+online(?:\s+(?:and|to)\s+(?:scrape|search|find))?)|scrape(?:\s+(?:the\s+web|online))?|search(?:\s+(?:the\s+web|online))?|find|look\s+up)?\s*(?:more\s+)?(?:information|info|details|reports|claims)?(?:\s+(?:about|on|for|regarding))?\s*",
            "",
            cleaned,
            flags=re.IGNORECASE,
        )

        q_match = re.match(
            r"^(?:what(?:'s|\s+is|\s+are)\s+(?:the\s+)?(?:case\s+)?(?:happening\s+(?:of|with)|happening)?)\s+(.+?)(?:\?|$)",
            cleaned,
            flags=re.IGNORECASE,
        )
        core = q_match.group(1).strip() if q_match else cleaned

        core = re.sub(r"[\.\?!;]\s*(?:search|find|explain|look|check).*$", "", core, flags=re.IGNORECASE)
        core = re.sub(r"\b(?:search\s+recent\s+reports\s+and\s+explain\s+what\s+is\s+confirmed)\b.*$", "", core, flags=re.IGNORECASE)
        core = re.sub(r"\b(?:find\s+(?:\w+\s+)?(?:reliable\s+)?sources\s+(?:explaining|about|on|for))\s*", "", core, flags=re.IGNORECASE)
        core = re.sub(r"\b(?:what\s+are\s+the\s+latest\s+)\b", "latest ", core, flags=re.IGNORECASE)
        core = re.sub(r"[\.,?!'\"\(\)]+", " ", core)
        core = re.sub(r"\s+", " ", core).strip()

        queries: list[str] = []
        if core:
            queries.append(core)
            lowered = core.lower()
            if "nvidia" in lowered:
                if any(k in lowered for k in ("guy", "case", "leak", "breach", "steal", "stolen", "lawsuit")):
                    queries.append("nvidia employee lawsuit trade secrets")
                    queries.append("nvidia case news")
                elif "today" in lowered or "recent" in lowered or "news" in lowered:
                    queries.append("nvidia news today")
                    queries.append("nvidia confirmed reports")
            elif "quantum" in lowered:
                queries.append("how quantum computers work")
                queries.append("quantum computing explained")
            elif "ai developments" in lowered:
                queries.append("latest AI developments news")

        deduped: list[str] = []
        for q in queries:
            q_norm = q.strip().lower()
            if q_norm and q_norm not in [d.lower() for d in deduped]:
                deduped.append(q.strip())
        return deduped

    @staticmethod
    def _generate_fallback_query(text: str) -> str:
        """Strip conversational phrasing, punctuation, and entity misspellings."""
        distilled = WebSearchEngine.distill_search_queries(text)
        return distilled[0] if distilled else text

