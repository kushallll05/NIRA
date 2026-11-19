"""Web content and article extractor with metadata parsing and injection scanning."""

from __future__ import annotations

import html
import re
from typing import Any
from urllib.parse import urljoin

from guardian.boundary.trust import TrustBoundary
from web.models import ExtractedArticle, FetchedPage


class ContentExtractor:
    """Parses raw HTML into structured ExtractedArticle with metadata and injection screening."""

    BOILERPLATE_TAGS = (
        r"<script[^>]*>.*?</script>",
        r"<style[^>]*>.*?</style>",
        r"<noscript[^>]*>.*?</noscript>",
        r"<nav[^>]*>.*?</nav>",
        r"<header[^>]*>.*?</header>",
        r"<footer[^>]*>.*?</footer>",
        r"<aside[^>]*>.*?</aside>",
        r"<form[^>]*>.*?</form>",
        r"<svg[^>]*>.*?</svg>",
        r"<iframe[^>]*>.*?</iframe>",
        r"<!--.*?-->",
    )

    def __init__(self, trust_boundary: TrustBoundary | None = None) -> None:
        self.trust_boundary = trust_boundary or TrustBoundary()

    def extract(
        self,
        page_or_html: str | FetchedPage,
        url: str = "",
        max_chars: int = 25_000,
    ) -> ExtractedArticle:
        """Extract article text, metadata, and links, screening for injections."""
        if isinstance(page_or_html, FetchedPage):
            raw_html = page_or_html.html_content
            target_url = page_or_html.url or url
        else:
            raw_html = page_or_html
            target_url = url

        if not raw_html:
            return ExtractedArticle(
                url=target_url,
                title="",
                text="",
            )

        title = self.extract_title(raw_html, fallback="Web Article")
        author = self.extract_author(raw_html)
        pub_date = self.extract_publication_date(raw_html)
        canonical = self.extract_canonical_url(raw_html, target_url)
        links = self.extract_links(raw_html, target_url)

        # Article text extraction
        cleaned_text = self.extract_main_text(raw_html)

        if len(cleaned_text) > max_chars:
            cleaned_text = cleaned_text[:max_chars].rsplit(" ", 1)[0] + "..."

        # Screen through TrustBoundary
        has_injection, injection_details = self.trust_boundary.detect_injection(cleaned_text)

        word_count = len(cleaned_text.split())

        return ExtractedArticle(
            url=canonical or target_url,
            title=title,
            text=cleaned_text,
            author=author,
            published_date=pub_date,
            canonical_url=canonical,
            links=links,
            word_count=word_count,
            has_injection_risk=has_injection,
            injection_details=injection_details,
        )

    def extract_main_text(self, raw_html: str) -> str:
        """Strip non-content elements and extract article or core text."""
        text = raw_html

        # Strip scripts, styles, forms, boilerplate
        for pat in self.BOILERPLATE_TAGS:
            text = re.sub(pat, " ", text, flags=re.IGNORECASE | re.DOTALL)

        # Prioritize <article> or <main> if available
        article_match = re.search(
            r"<article[^>]*>(.*?)</article>",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        ) or re.search(
            r"<main[^>]*>(.*?)</main>",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )

        content_html = article_match.group(1) if article_match else text

        # Replace block tags with newline markers
        content_html = re.sub(
            r"<(?:p|div|h[1-6]|li|tr|blockquote)[^>]*>",
            "\n",
            content_html,
            flags=re.IGNORECASE,
        )
        content_html = re.sub(r"<br\s*/?>", "\n", content_html, flags=re.IGNORECASE)

        # Strip remaining tags
        content_html = re.sub(r"<[^>]+>", " ", content_html)

        # Unescape HTML entities
        content_html = html.unescape(content_html)

        # Clean whitespace line by line
        lines = [line.strip() for line in content_html.split("\n")]
        # Keep non-empty lines, collapse consecutive blank lines
        cleaned_lines: list[str] = []
        for line in lines:
            if line:
                cleaned_lines.append(line)

        return "\n".join(cleaned_lines)

    def extract_title(self, raw_html: str, fallback: str = "Web Article") -> str:
        """Extract title from meta tags or <title>."""
        og_title = re.search(
            r'<meta[^>]*property=["\']og:title["\'][^>]*content=["\']([^"\']+)["\']',
            raw_html,
            flags=re.IGNORECASE,
        ) or re.search(
            r'<meta[^>]*content=["\']([^"\']+)["\'][^>]*property=["\']og:title["\']',
            raw_html,
            flags=re.IGNORECASE,
        )
        if og_title:
            return html.unescape(og_title.group(1)).strip()

        title_tag = re.search(
            r"<title[^>]*>(.*?)</title>",
            raw_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if title_tag:
            clean = html.unescape(title_tag.group(1)).strip()
            return re.sub(r"\s+", " ", clean) or fallback

        h1_tag = re.search(
            r"<h1[^>]*>(.*?)</h1>",
            raw_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if h1_tag:
            clean = html.unescape(re.sub(r"<[^>]+>", "", h1_tag.group(1))).strip()
            if clean:
                return re.sub(r"\s+", " ", clean)

        return fallback

    def extract_author(self, raw_html: str) -> str | None:
        """Extract author metadata if present."""
        author_match = re.search(
            r'<meta[^>]*name=["\']author["\'][^>]*content=["\']([^"\']+)["\']',
            raw_html,
            flags=re.IGNORECASE,
        ) or re.search(
            r'<meta[^>]*property=["\']article:author["\'][^>]*content=["\']([^"\']+)["\']',
            raw_html,
            flags=re.IGNORECASE,
        )
        if author_match:
            return html.unescape(author_match.group(1)).strip()
        return None

    def extract_publication_date(self, raw_html: str) -> str | None:
        """Extract publication or update timestamp from metadata."""
        date_patterns = [
            r'<meta[^>]*property=["\']article:published_time["\'][^>]*content=["\']([^"\']+)["\']',
            r'<meta[^>]*name=["\'](?:date|pubdate|publication_date)["\'][^>]*content=["\']([^"\']+)["\']',
            r'<time[^>]*datetime=["\']([^"\']+)["\']',
        ]
        for pat in date_patterns:
            m = re.search(pat, raw_html, flags=re.IGNORECASE)
            if m:
                return m.group(1).strip()
        return None

    def extract_canonical_url(self, raw_html: str, base_url: str = "") -> str | None:
        """Extract canonical URL link."""
        m = re.search(
            r'<link[^>]*rel=["\']canonical["\'][^>]*href=["\']([^"\']+)["\']',
            raw_html,
            flags=re.IGNORECASE,
        )
        if m:
            href = m.group(1).strip()
            return urljoin(base_url, href) if base_url else href
        return None

    def extract_links(self, raw_html: str, base_url: str = "", max_links: int = 20) -> list[str]:
        """Extract contextual hyperlinks within the page."""
        links: list[str] = []
        matches = re.findall(r'<a[^>]*href=["\']([^"\'#]+)["\']', raw_html, flags=re.IGNORECASE)
        for href in matches:
            full_url = urljoin(base_url, href) if base_url else href
            if full_url.startswith(("http://", "https://")) and full_url not in links:
                links.append(full_url)
            if len(links) >= max_links:
                break
        return links
