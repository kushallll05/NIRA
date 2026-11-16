"""Web content extractor and sanitizer for NIRA Web Learning.

Extracts core textual content from web pages and inspects untrusted data
through TrustBoundary to prevent prompt-injection attacks.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import html
import re
from typing import Any

from guardian.boundary.trust import TrustBoundary


@dataclass
class ExtractedContent:
    """Represents safely extracted and sanitized web content."""

    url: str
    title: str
    text: str
    word_count: int
    extracted_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    has_injection_risk: bool = False
    injection_details: str = ""
    source: str = "web"

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "text": self.text,
            "word_count": self.word_count,
            "extracted_at": self.extracted_at,
            "has_injection_risk": self.has_injection_risk,
            "injection_details": self.injection_details,
            "source": self.source,
        }


class WebExtractor:
    """Parses raw HTML/text into clean, injection-screened content."""

    STRIP_TAGS = (
        r"<script[^>]*>.*?</script>",
        r"<style[^>]*>.*?</style>",
        r"<nav[^>]*>.*?</nav>",
        r"<header[^>]*>.*?</header>",
        r"<footer[^>]*>.*?</footer>",
        r"<aside[^>]*>.*?</aside>",
        r"<!--.*?-->",
    )

    def __init__(self, trust_boundary: TrustBoundary | None = None) -> None:
        self.trust_boundary = trust_boundary or TrustBoundary()

    def clean_html(self, raw_html: str) -> str:
        """Strip non-content elements and extract visible text."""
        if not raw_html:
            return ""

        text = raw_html

        # Remove boilerplate and script tags
        for pat in self.STRIP_TAGS:
            text = re.sub(pat, " ", text, flags=re.IGNORECASE | re.DOTALL)

        # Convert block tags to line breaks
        text = re.sub(
            r"<(?:p|div|h[1-6]|li|tr|br)[^>]*>",
            "\n",
            text,
            flags=re.IGNORECASE,
        )

        # Strip remaining HTML tags
        text = re.sub(r"<[^>]+>", " ", text)

        # Unescape HTML entities
        text = html.unescape(text)

        # Normalize whitespace
        lines = [line.strip() for line in text.split("\n")]
        cleaned_lines = [line for line in lines if line]
        return "\n".join(cleaned_lines)

    def extract_title(self, raw_html: str, fallback: str = "Web Page") -> str:
        """Extract title from HTML <title> tag if present."""
        if not raw_html:
            return fallback

        match = re.search(
            r"<title[^>]*>(.*?)</title>",
            raw_html,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if match:
            title = html.unescape(match.group(1)).strip()
            # Collapse whitespace
            title = re.sub(r"\s+", " ", title)
            return title or fallback
        return fallback

    def extract(
        self,
        raw_html: str,
        url: str = "",
        title_fallback: str = "Web Page",
        max_chars: int = 25_000,
    ) -> ExtractedContent:
        """Extract text, scan for injection risks, and return ExtractedContent."""
        title = self.extract_title(raw_html, fallback=title_fallback)
        text = self.clean_html(raw_html)

        if len(text) > max_chars:
            text = text[:max_chars]

        # Scan through TrustBoundary
        has_injection, injection_details = self.trust_boundary.detect_injection(text)

        words = len(text.split())

        return ExtractedContent(
            url=url,
            title=title,
            text=text,
            word_count=words,
            has_injection_risk=has_injection,
            injection_details=injection_details,
            source="web",
        )

