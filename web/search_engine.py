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
            # Default provider cascade: API providers if keys present, then DuckDuckGo, then browser fallback
            self.providers = [
                BraveSearchProvider(vault=vault),
                TavilySearchProvider(vault=vault),
                SerpAPISearchProvider(vault=vault),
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

        # 3. If primary query yielded nothing, try query simplification
        if not all_results:
            simplified = self._generate_fallback_query(clean_text)
            if simplified and simplified.lower() != clean_text.lower():
                alt_sq = SearchQuery(query=simplified, max_results=max_results)
                for provider in active_providers:
                    try:
                        results = provider.search(alt_sq)
                        if results:
                            all_results.extend(results)
                            break
                    except Exception:
                        continue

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
    def _generate_fallback_query(text: str) -> str:
        """Strip conversational phrasing, punctuation, and entity misspellings."""
        cleaned = re.sub(
            r"\b(?:what\s+(?:is|are|happened|happening)|why\s+(?:is|are)|how\s+(?:did|does)|tell\s+me\s+about|case\s+happening|happening\s+with|in\s+the\s+news|so\s+much\s+lately|lately|news\s+about|please|can\s+you|search\s+for|find\s+sources)\b",
            " ",
            text,
            flags=re.IGNORECASE,
        )
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        # Normalise entity typos
        cleaned = re.sub(r"\bnivida\b", "nvidia", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\bgoogel\b", "google", cleaned, flags=re.IGNORECASE)
        return cleaned

