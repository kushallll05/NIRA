"""Search provider implementations for NIRA Web Intelligence."""

from __future__ import annotations

from abc import ABC, abstractmethod
import html
import logging
import os
import re
from typing import Any
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import requests

from web.models import SearchQuery, SearchResultItem
from web.tavily_tracker import TavilyCreditTracker

logger = logging.getLogger(__name__)


class SearchProvider(ABC):
    """Abstract interface for all web search providers."""

    def __init__(self, name: str, timeout: float = 8.0) -> None:
        self.name = name
        self.timeout = timeout

    @abstractmethod
    def is_available(self) -> bool:
        """Return True if this provider is configured and ready."""
        pass

    @abstractmethod
    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        """Execute a search query and return normalized results."""
        pass


class BraveSearchProvider(SearchProvider):
    """Brave Search API integration."""

    ENDPOINT = "https://api.search.brave.com/res/v1/web/search"

    def __init__(
        self,
        api_key: str | None = None,
        vault: Any | None = None,
        timeout: float = 8.0,
    ) -> None:
        super().__init__(name="brave", timeout=timeout)
        self._api_key = api_key
        self.vault = vault

    def _get_key(self) -> str | None:
        if self._api_key:
            return self._api_key
        if self.vault:
            try:
                k = self.vault.get_secret("BRAVE_API_KEY")
                if k:
                    return k
            except Exception:
                pass
        return os.environ.get("BRAVE_API_KEY")

    def is_available(self) -> bool:
        return bool(self._get_key())

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        key = self._get_key()
        if not key:
            return []

        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": key,
            "User-Agent": "NiraWebIntelligence/1.0",
        }
        params = {
            "q": query.query,
            "count": min(query.max_results, 20),
        }

        try:
            resp = requests.get(
                self.ENDPOINT,
                headers=headers,
                params=params,
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            web_results = data.get("web", {}).get("results", [])
            items: list[SearchResultItem] = []

            for r in web_results:
                title = r.get("title", "")
                url = r.get("url", "")
                snippet = r.get("description", "")
                pub_date = r.get("page_age")
                if title and url:
                    items.append(
                        SearchResultItem(
                            title=title,
                            url=url,
                            snippet=snippet,
                            published_date=pub_date,
                            provider=self.name,
                        )
                    )
            return items
        except Exception:
            return []


class TavilySearchProvider(SearchProvider):
    """Tavily Search API integration with monthly credit tracking."""

    ENDPOINT = "https://api.tavily.com/search"

    def __init__(
        self,
        api_key: str | None = None,
        vault: Any | None = None,
        tracker: TavilyCreditTracker | None = None,
        timeout: float = 8.0,
    ) -> None:
        super().__init__(name="tavily", timeout=timeout)
        self._api_key = api_key
        self.vault = vault
        self.tracker = tracker or TavilyCreditTracker()

    def _get_key(self) -> str | None:
        if self._api_key:
            return self._api_key
        if self.vault:
            try:
                k = self.vault.get_secret("TAVILY_API_KEY")
                if k:
                    return k
            except Exception:
                pass
        key = os.environ.get("TAVILY_API_KEY")
        if not key:
            try:
                from pathlib import Path
                for p in [Path(".env"), Path(__file__).resolve().parent.parent / ".env"]:
                    if p.is_file():
                        for line in p.read_text(encoding="utf-8").splitlines():
                            line = line.strip()
                            if line.startswith("TAVILY_API_KEY="):
                                k = line.split("=", 1)[1].strip().strip("'\"")
                                if k:
                                    os.environ["TAVILY_API_KEY"] = k
                                    return k
            except Exception:
                pass
        return key

    def is_available(self) -> bool:
        if not self._get_key():
            return False
        if self.tracker and self.tracker.is_empty():
            return False
        return True

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        key = self._get_key()
        if not key:
            return []

        search_depth = getattr(query, "search_depth", "basic") or "basic"
        cost = 2 if search_depth == "advanced" else 1

        if self.tracker and not self.tracker.can_consume(cost):
            limit = self.tracker.limit
            msg = f"Tavily credits are empty (0/{limit} remaining)"
            logger.warning(msg)
            print(msg)
            return []

        payload = {
            "api_key": key,
            "query": query.query,
            "max_results": query.max_results,
            "search_depth": search_depth,
            "include_answer": False,
        }

        try:
            resp = requests.post(
                self.ENDPOINT,
                json=payload,
                timeout=self.timeout,
            )
            if resp.status_code == 429 or resp.status_code == 432:
                if self.tracker:
                    self.tracker.mark_exhausted()
                return []

            if resp.status_code != 200:
                logger.warning("Tavily search request failed with status %d: %s", resp.status_code, resp.text[:200])
                try:
                    err_json = resp.json()
                    detail = str(err_json.get("detail", "")).lower()
                    if "limit" in detail or "quota" in detail or "credit" in detail:
                        if self.tracker:
                            self.tracker.mark_exhausted()
                except Exception:
                    pass
                return []

            data = resp.json()
            results = data.get("results", [])
            items: list[SearchResultItem] = []

            for r in results:
                title = r.get("title", "")
                url = r.get("url", "")
                snippet = r.get("content", "")
                pub_date = r.get("published_date")
                score = float(r.get("score", 0.0))
                if title and url:
                    items.append(
                        SearchResultItem(
                            title=title,
                            url=url,
                            snippet=snippet,
                            published_date=pub_date,
                            provider=self.name,
                            score=score,
                        )
                    )

            # Deduct credits upon successful search response
            if self.tracker:
                self.tracker.consume_credits(cost)

            return items
        except Exception as exc:
            logger.warning("Tavily search exception: %s", exc)
            return []


class SerpAPISearchProvider(SearchProvider):
    """SerpAPI Google Search integration."""

    ENDPOINT = "https://serpapi.com/search"

    def __init__(
        self,
        api_key: str | None = None,
        vault: Any | None = None,
        timeout: float = 8.0,
    ) -> None:
        super().__init__(name="serpapi", timeout=timeout)
        self._api_key = api_key
        self.vault = vault

    def _get_key(self) -> str | None:
        if self._api_key:
            return self._api_key
        if self.vault:
            try:
                k = self.vault.get_secret("SERPAPI_API_KEY")
                if k:
                    return k
            except Exception:
                pass
        return os.environ.get("SERPAPI_API_KEY")

    def is_available(self) -> bool:
        return bool(self._get_key())

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        key = self._get_key()
        if not key:
            return []

        params = {
            "api_key": key,
            "q": query.query,
            "num": query.max_results,
            "engine": "google",
        }

        try:
            resp = requests.get(
                self.ENDPOINT,
                params=params,
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            organic = data.get("organic_results", [])
            items: list[SearchResultItem] = []

            for r in organic:
                title = r.get("title", "")
                url = r.get("link", "")
                snippet = r.get("snippet", "")
                pub_date = r.get("date")
                if title and url:
                    items.append(
                        SearchResultItem(
                            title=title,
                            url=url,
                            snippet=snippet,
                            published_date=pub_date,
                            provider=self.name,
                        )
                    )
            return items
        except Exception:
            return []


class BingSearchProvider(SearchProvider):
    """Microsoft Bing Web Search provider with official Azure API and zero-credential web fallback."""

    ENDPOINT = "https://api.bing.microsoft.com/v7.0/search"
    PUBLIC_ENDPOINT = "https://www.bing.com/search"
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )

    def __init__(
        self,
        api_key: str | None = None,
        vault: Any | None = None,
        timeout: float = 8.0,
    ) -> None:
        super().__init__(name="bing", timeout=timeout)
        self._api_key = api_key
        self.vault = vault

    def _get_key(self) -> str | None:
        if self._api_key:
            return self._api_key
        if self.vault:
            try:
                k = self.vault.get_secret("BING_API_KEY")
                if k:
                    return k
            except Exception:
                pass
        return os.environ.get("BING_API_KEY")

    def is_available(self) -> bool:
        return True

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        key = self._get_key()
        if key:
            items = self._search_api(query, key)
            if items:
                return items
        return self._search_public(query)

    def _search_api(self, query: SearchQuery, key: str) -> list[SearchResultItem]:
        headers = {
            "Ocp-Apim-Subscription-Key": key,
            "User-Agent": "NiraWebIntelligence/1.0",
        }
        params = {
            "q": query.query,
            "count": query.max_results,
        }

        try:
            resp = requests.get(
                self.ENDPOINT,
                headers=headers,
                params=params,
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                return []

            data = resp.json()
            pages = data.get("webPages", {}).get("value", [])
            items: list[SearchResultItem] = []

            for r in pages:
                title = r.get("name", "")
                url = r.get("url", "")
                snippet = r.get("snippet", "")
                pub_date = r.get("datePublished")
                if title and url:
                    items.append(
                        SearchResultItem(
                            title=title,
                            url=url,
                            snippet=snippet,
                            published_date=pub_date,
                            provider=self.name,
                        )
                    )
            return items
        except Exception:
            return []

    def _search_public(self, query: SearchQuery) -> list[SearchResultItem]:
        headers = {
            "User-Agent": self.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        try:
            resp = requests.get(
                self.PUBLIC_ENDPOINT,
                headers=headers,
                params={"q": query.query},
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                return []

            blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', resp.text, flags=re.DOTALL)
            items: list[SearchResultItem] = []
            for b in blocks:
                if len(items) >= query.max_results:
                    break
                m = re.search(r'<h2><a[^>]*href="([^"]+)"[^>]*>(.*?)</a></h2>', b, flags=re.DOTALL)
                if m:
                    raw_url, raw_title = m.group(1), m.group(2)
                    clean_url = self._clean_bing_url(raw_url)
                    title = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                    s_m = re.search(r'<p[^>]*>(.*?)</p>', b, flags=re.DOTALL)
                    snippet = html.unescape(re.sub(r"<[^>]+>", "", s_m.group(1))).strip() if s_m else ""
                    if title and clean_url:
                        items.append(
                            SearchResultItem(
                                title=title,
                                url=clean_url,
                                snippet=snippet,
                                provider=self.name,
                            )
                        )
            return items
        except Exception:
            return []

    @staticmethod
    def _clean_bing_url(raw_url: str) -> str:
        """Decode destination URL from Bing click-tracking redirect."""
        unescaped = html.unescape(raw_url)
        if "bing.com/ck/a" in unescaped and "u=" in unescaped:
            m = re.search(r"[?&]u=a1([^&]+)", unescaped)
            if m:
                b64 = m.group(1)
                b64 += "=" * ((4 - len(b64) % 4) % 4)
                try:
                    import base64
                    decoded = base64.b64decode(b64.replace("-", "+").replace("_", "/")).decode("utf-8", errors="ignore")
                    if decoded.startswith("http://") or decoded.startswith("https://"):
                        return decoded
                except Exception:
                    pass
        return unescaped


class DuckDuckGoProvider(SearchProvider):
    """Zero-credential fallback search provider using multi-tiered DuckDuckGo endpoints."""

    HTML_ENDPOINT = "https://html.duckduckgo.com/html/"
    LITE_ENDPOINT = "https://lite.duckduckgo.com/lite/"
    JSON_ENDPOINT = "https://api.duckduckgo.com/"
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36 NiraWebIntelligence/1.0"
    )

    def __init__(self, timeout: float = 8.0) -> None:
        super().__init__(name="duckduckgo", timeout=timeout)
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.USER_AGENT})

    def is_available(self) -> bool:
        return True

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        clean_query = query.query.strip()
        if not clean_query:
            return []

        # 1. HTML Endpoint
        try:
            resp = self.session.post(
                self.HTML_ENDPOINT,
                data={"q": clean_query},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                items = self._parse_html(resp.text, query.max_results)
                if items:
                    return items
        except Exception:
            pass

        # 2. Lite Endpoint
        try:
            resp = self.session.post(
                self.LITE_ENDPOINT,
                data={"q": clean_query},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                items = self._parse_lite(resp.text, query.max_results)
                if items:
                    return items
        except Exception:
            pass

        # 3. Instant Answer API
        try:
            resp = self.session.get(
                self.JSON_ENDPOINT,
                params={"q": clean_query, "format": "json", "no_html": "1"},
                timeout=self.timeout,
            )
            if resp.status_code == 200:
                items = self._parse_json(resp.json(), query.max_results)
                if items:
                    return items
        except Exception:
            pass

        return []

    def _parse_html(self, raw_html: str, max_results: int) -> list[SearchResultItem]:
        items: list[SearchResultItem] = []
        blocks = re.findall(
            r'<div[^>]*class="[^"]*(?:result__body|result\b)[^"]*"[^>]*>(.*?)</div>',
            raw_html,
            flags=re.DOTALL,
        )
        if not blocks:
            # Fallback if block splitting didn't catch divs
            blocks = [raw_html]

        for block in blocks:
            if len(items) >= max_results:
                break
            link_match = re.search(
                r'<a[^>]*href="([^"]+)"[^>]*class="[^"]*(?:result__a|result__title)[^"]*"[^>]*>(.*?)</a>',
                block,
                flags=re.DOTALL,
            ) or re.search(
                r'<a[^>]*class="[^"]*(?:result__a|result__title)[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                block,
                flags=re.DOTALL,
            )
            if not link_match:
                continue

            raw_url = link_match.group(1)
            raw_title = link_match.group(2)
            url = self._clean_url(raw_url)
            title = self._clean_tags(raw_title)

            snip_match = re.search(
                r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
                block,
                flags=re.DOTALL,
            )
            snippet = self._clean_tags(snip_match.group(1)) if snip_match else ""

            if url and title:
                items.append(
                    SearchResultItem(
                        title=title,
                        url=url,
                        snippet=snippet,
                        provider=self.name,
                    )
                )
        return items

    def _parse_lite(self, raw_html: str, max_results: int) -> list[SearchResultItem]:
        items: list[SearchResultItem] = []
        links = re.findall(
            r'<a[^>]*class="[^"]*result-link[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
            raw_html,
            flags=re.DOTALL,
        )
        snippets = re.findall(
            r'<td[^>]*class="[^"]*result-snippet[^"]*"[^>]*>(.*?)</td>',
            raw_html,
            flags=re.DOTALL,
        )

        for idx, (raw_url, raw_title) in enumerate(links):
            if len(items) >= max_results:
                break
            url = self._clean_url(raw_url)
            title = self._clean_tags(raw_title)
            snippet = self._clean_tags(snippets[idx]) if idx < len(snippets) else ""
            if url and title:
                items.append(
                    SearchResultItem(
                        title=title,
                        url=url,
                        snippet=snippet,
                        provider=self.name,
                    )
                )
        return items

    def _parse_json(self, data: dict, max_results: int) -> list[SearchResultItem]:
        items: list[SearchResultItem] = []
        abstract_text = data.get("AbstractText", "")
        abstract_url = data.get("AbstractURL", "")
        heading = data.get("Heading", "")
        if abstract_text and abstract_url:
            items.append(
                SearchResultItem(
                    title=heading or "Summary",
                    url=abstract_url,
                    snippet=abstract_text,
                    provider=self.name,
                )
            )

        for item in data.get("RelatedTopics", []):
            if len(items) >= max_results:
                break
            if isinstance(item, dict) and item.get("FirstURL") and item.get("Text"):
                items.append(
                    SearchResultItem(
                        title=item.get("Text", "")[:60],
                        url=item.get("FirstURL", ""),
                        snippet=item.get("Text", ""),
                        provider=self.name,
                    )
                )
        return items

    @staticmethod
    def _clean_url(raw_url: str) -> str:
        if "uddg=" in raw_url:
            match = re.search(r"uddg=([^&]+)", raw_url)
            if match:
                return unquote(match.group(1))
        return raw_url

    @staticmethod
    def _clean_tags(text: str) -> str:
        cleaned = re.sub(r"<[^>]+>", "", text)
        return html.unescape(cleaned).strip()


class GoogleNewsRSSProvider(SearchProvider):
    """Zero-credential provider fetching Google News RSS feed for real-time topics and queries."""

    ENDPOINT = "https://news.google.com/rss/search"
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/130.0.0.0 Safari/537.36"
    )

    def __init__(self, timeout: float = 8.0) -> None:
        super().__init__(name="google_news", timeout=timeout)

    def is_available(self) -> bool:
        return True

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        clean_query = query.query.strip()
        if not clean_query:
            return []

        try:
            headers = {"User-Agent": self.USER_AGENT}
            params = {
                "q": clean_query,
                "hl": "en-IN",
                "gl": "IN",
                "ceid": "IN:en",
            }
            resp = requests.get(
                self.ENDPOINT,
                params=params,
                headers=headers,
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                resp = requests.get(
                    self.ENDPOINT,
                    params={"q": clean_query},
                    headers=headers,
                    timeout=self.timeout,
                )
                if resp.status_code != 200:
                    return []

            root = ET.fromstring(resp.content)
            items: list[SearchResultItem] = []
            for item_elem in root.findall(".//item"):
                if len(items) >= query.max_results:
                    break
                title_elem = item_elem.find("title")
                link_elem = item_elem.find("link")
                desc_elem = item_elem.find("description")
                pub_elem = item_elem.find("pubDate")

                title = title_elem.text if title_elem is not None and title_elem.text else ""
                url = link_elem.text if link_elem is not None and link_elem.text else ""
                desc = desc_elem.text if desc_elem is not None and desc_elem.text else ""
                pub_date = pub_elem.text if pub_elem is not None and pub_elem.text else None

                snippet = re.sub(r"<[^>]+>", "", desc) if desc else ""
                snippet = html.unescape(snippet).strip()

                if title and url:
                    items.append(
                        SearchResultItem(
                            title=title,
                            url=url,
                            snippet=snippet,
                            published_date=pub_date,
                            provider=self.name,
                        )
                    )
            return items
        except Exception:
            return []


class BrowserSearchProviderFallback(SearchProvider):
    """Fallback search provider leveraging Playwright browser controller when available."""

    def __init__(self, browser_controller: Any | None = None, timeout: float = 12.0) -> None:
        super().__init__(name="browser_fallback", timeout=timeout)
        self.browser_controller = browser_controller

    def is_available(self) -> bool:
        return self.browser_controller is not None

    def search(self, query: SearchQuery) -> list[SearchResultItem]:
        if not self.browser_controller:
            return []

        try:
            # If browser controller has headless search capabilities or can extract links
            # We don't want to launch a loud visible browser during background search
            # Only use if explicitly configured for headless extraction
            return []
        except Exception:
            return []
