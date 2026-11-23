"""Web searcher for NIRA Web Learning.

Performs web searches using DuckDuckGo HTML parsing or direct HTTP retrieval,
returning structured search results with URLs, titles, and snippets.
"""

from __future__ import annotations

from dataclasses import dataclass
import html
import re
from urllib.parse import unquote
import xml.etree.ElementTree as ET

import requests


@dataclass
class SearchResult:
    """Represents a single web search hit."""

    title: str
    url: str
    snippet: str

    def to_dict(self) -> dict[str, str]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
        }


class WebSearcher:
    """Executes search queries and extracts candidate links and snippets."""

    SEARCH_ENDPOINT = "https://html.duckduckgo.com/html/"
    USER_AGENT = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36 NiraWebLearning/1.0"
    )

    def __init__(self, timeout: float = 10.0) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": self.USER_AGENT})

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        """Perform a web search and return the top search results with multi-tier fallback."""
        if not query or not query.strip():
            return []

        clean_query = query.strip()

        # 1. Primary: DuckDuckGo standard HTML endpoint
        try:
            response = self.session.post(
                self.SEARCH_ENDPOINT,
                data={"q": clean_query},
                timeout=self.timeout,
            )
            if response.status_code == 200:
                results = self._parse_duckduckgo_html(response.text, max_results=max_results)
                if results:
                    return results
        except Exception:
            pass

        # 2. Secondary fallback: DuckDuckGo Lite endpoint
        try:
            response = self.session.post(
                "https://lite.duckduckgo.com/lite/",
                data={"q": clean_query},
                timeout=self.timeout,
            )
            if response.status_code == 200:
                results = self._parse_duckduckgo_lite_html(response.text, max_results=max_results)
                if results:
                    return results
        except Exception:
            pass

        # 3. Tertiary fallback: DuckDuckGo Instant Answer JSON API
        try:
            response = self.session.get(
                "https://api.duckduckgo.com/",
                params={"q": clean_query, "format": "json", "no_html": "1", "skip_disambig": "1"},
                timeout=self.timeout,
            )
            if response.status_code == 200:
                results = self._parse_duckduckgo_json(response.json(), max_results=max_results)
                if results:
                    return results
        except Exception:
            pass

        # 4. Quaternary fallback: Google News RSS endpoint
        try:
            response = self.session.get(
                "https://news.google.com/rss/search",
                params={"q": clean_query},
                timeout=self.timeout,
            )
            if response.status_code == 200:
                root = ET.fromstring(response.content)
                rss_items: list[SearchResult] = []
                for item in root.findall(".//item")[:max_results]:
                    t_elem = item.find("title")
                    l_elem = item.find("link")
                    d_elem = item.find("description")
                    title = t_elem.text if t_elem is not None and t_elem.text else ""
                    link = l_elem.text if l_elem is not None and l_elem.text else ""
                    desc = d_elem.text if d_elem is not None and d_elem.text else ""
                    desc = re.sub(r"<[^>]+>", "", desc)
                    desc = html.unescape(desc).strip()
                    if title and link:
                        rss_items.append(SearchResult(title=title, url=link, snippet=desc))
                if rss_items:
                    return rss_items
        except Exception:
            pass

        # 5. Quinary fallback: Bing public search
        try:
            response = self.session.get(
                "https://www.bing.com/search",
                params={"q": clean_query},
                timeout=self.timeout,
            )
            if response.status_code == 200:
                blocks = re.findall(r'<li class="b_algo"[^>]*>(.*?)</li>', response.text, flags=re.DOTALL)
                bing_items: list[SearchResult] = []
                for b in blocks[:max_results]:
                    m = re.search(r'<h2><a[^>]*href="([^"]+)"[^>]*>(.*?)</a></h2>', b, flags=re.DOTALL)
                    if m:
                        raw_url, raw_title = m.group(1), m.group(2)
                        t = html.unescape(re.sub(r"<[^>]+>", "", raw_title)).strip()
                        s_m = re.search(r'<p[^>]*>(.*?)</p>', b, flags=re.DOTALL)
                        snip = html.unescape(re.sub(r"<[^>]+>", "", s_m.group(1))).strip() if s_m else ""
                        if t and raw_url:
                            bing_items.append(SearchResult(title=t, url=raw_url, snippet=snip))
                if bing_items:
                    return bing_items
        except Exception:
            pass

        return []

    def fetch_url(self, url: str, max_bytes: int = 500_000) -> str:
        """Fetch raw HTML content from a URL safely."""
        if not url or not (url.startswith("http://") or url.startswith("https://")):
            return ""

        try:
            response = self.session.get(
                url,
                timeout=self.timeout,
                stream=True,
            )
            if response.status_code != 200:
                return ""

            chunks = []
            total = 0
            for chunk in response.iter_content(chunk_size=16384, decode_unicode=True):
                if not chunk:
                    break
                chunks.append(chunk)
                total += len(chunk)
                if total >= max_bytes:
                    break

            return "".join(chunks)
        except Exception:
            return ""

    def _parse_duckduckgo_html(
        self,
        raw_html: str,
        max_results: int = 5,
    ) -> list[SearchResult]:
        """Extract results from DuckDuckGo HTML response."""
        results: list[SearchResult] = []

        # Results are inside <div class="result ..."> or links with class="result__snippet"
        # Match result links: <a class="result__url" href="..."> or <a class="result__snippet" href="...">
        blocks = re.findall(
            r'<div[^>]*class="[^"]*result__body[^"]*"[^>]*>(.*?)</div>\s*</div>',
            raw_html,
            flags=re.DOTALL,
        )

        for block in blocks:
            if len(results) >= max_results:
                break

            # Extract title and URL
            title_match = re.search(
                r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                block,
                flags=re.DOTALL,
            ) or re.search(
                r'<a[^>]*class="[^"]*result__title[^"]*"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                block,
                flags=re.DOTALL,
            )

            # Fallback title link
            if not title_match:
                title_match = re.search(
                    r'<a[^>]*href="([^"]+)"[^>]*class="[^"]*result__a[^"]*"[^>]*>(.*?)</a>',
                    block,
                    flags=re.DOTALL,
                )

            if not title_match:
                continue

            raw_url = title_match.group(1)
            raw_title = title_match.group(2)

            # Decode DuckDuckGo redirect url if needed (/l/?kh=-1&uddg=...)
            url = self._clean_duckduckgo_url(raw_url)
            title = self._clean_tags(raw_title)

            # Extract snippet
            snippet_match = re.search(
                r'<a[^>]*class="[^"]*result__snippet[^"]*"[^>]*>(.*?)</a>',
                block,
                flags=re.DOTALL,
            )
            snippet = self._clean_tags(snippet_match.group(1)) if snippet_match else ""

            if url and title:
                results.append(SearchResult(title=title, url=url, snippet=snippet))

        return results

    @staticmethod
    def _clean_duckduckgo_url(raw_url: str) -> str:
        """Extract target URL from DuckDuckGo redirect path."""
        if "uddg=" in raw_url:
            match = re.search(r"uddg=([^&]+)", raw_url)
            if match:
                return unquote(match.group(1))
        return raw_url

    @staticmethod
    def _clean_tags(text: str) -> str:
        """Remove HTML tags and unescape entities."""
        cleaned = re.sub(r"<[^>]+>", "", text)
        return html.unescape(cleaned).strip()

    def _parse_duckduckgo_lite_html(
        self,
        raw_html: str,
        max_results: int = 5,
    ) -> list[SearchResult]:
        """Extract results from DuckDuckGo Lite HTML response."""
        results: list[SearchResult] = []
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
            if len(results) >= max_results:
                break
            url = self._clean_duckduckgo_url(raw_url)
            title = self._clean_tags(raw_title)
            snippet = self._clean_tags(snippets[idx]) if idx < len(snippets) else ""
            if url and title:
                results.append(SearchResult(title=title, url=url, snippet=snippet))

        return results

    def _parse_duckduckgo_json(
        self,
        data: dict,
        max_results: int = 5,
    ) -> list[SearchResult]:
        """Extract results from DuckDuckGo Instant Answer JSON response."""
        results: list[SearchResult] = []
        abstract_text = data.get("AbstractText", "")
        abstract_url = data.get("AbstractURL", "")
        heading = data.get("Heading", "")
        if abstract_text and abstract_url:
            results.append(SearchResult(title=heading or "Summary", url=abstract_url, snippet=abstract_text))

        related = data.get("RelatedTopics", [])
        for item in related:
            if len(results) >= max_results:
                break
            if isinstance(item, dict) and item.get("FirstURL") and item.get("Text"):
                results.append(SearchResult(
                    title=item.get("Text", "")[:60],
                    url=item.get("FirstURL", ""),
                    snippet=item.get("Text", ""),
                ))
        return results

