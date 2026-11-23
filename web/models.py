"""Core data models for NIRA Web Intelligence subsystem."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse


@dataclass
class SearchQuery:
    """Represents a structured search request."""

    query: str
    intent: str = "general"
    time_range: str | None = None
    max_results: int = 5
    search_depth: str = "basic"

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "intent": self.intent,
            "time_range": self.time_range,
            "max_results": self.max_results,
            "search_depth": self.search_depth,
        }


@dataclass
class SearchResultItem:
    """Represents a single search hit across any provider."""

    title: str
    url: str
    snippet: str
    published_date: str | None = None
    provider: str = "unknown"
    retrieval_time: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    score: float = 0.0

    @property
    def domain(self) -> str:
        try:
            parsed = urlparse(self.url)
            return parsed.netloc.lower()
        except Exception:
            return ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "published_date": self.published_date,
            "provider": self.provider,
            "retrieval_time": self.retrieval_time,
            "score": self.score,
            "domain": self.domain,
        }


@dataclass
class FetchedPage:
    """Represents raw fetched content from a URL."""

    url: str
    status_code: int = 200
    html_content: str = ""
    content_type: str = "text/html"
    headers: dict[str, str] = field(default_factory=dict)
    is_browser_rendered: bool = False
    error: str | None = None

    @property
    def is_success(self) -> bool:
        return 200 <= self.status_code < 400 and bool(self.html_content)

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "status_code": self.status_code,
            "content_type": self.content_type,
            "is_browser_rendered": self.is_browser_rendered,
            "error": self.error,
            "content_length": len(self.html_content),
        }


@dataclass
class ExtractedArticle:
    """Represents cleaned, structured, and screened article content."""

    url: str
    title: str
    text: str
    author: str | None = None
    published_date: str | None = None
    canonical_url: str | None = None
    links: list[str] = field(default_factory=list)
    word_count: int = 0
    has_injection_risk: bool = False
    injection_details: str = ""
    extracted_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def domain(self) -> str:
        try:
            return urlparse(self.url).netloc.lower()
        except Exception:
            return ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "title": self.title,
            "text": self.text,
            "author": self.author,
            "published_date": self.published_date,
            "canonical_url": self.canonical_url,
            "links": self.links,
            "word_count": self.word_count,
            "has_injection_risk": self.has_injection_risk,
            "injection_details": self.injection_details,
            "extracted_at": self.extracted_at,
            "domain": self.domain,
        }


@dataclass
class VerifiedClaim:
    """Represents an atomic claim extracted and assessed for factual status."""

    claim: str
    status: str = "unverified"  # "verified", "alleged", "disputed", "unverified"
    supporting_sources: list[str] = field(default_factory=list)
    conflicting_sources: list[str] = field(default_factory=list)
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "claim": self.claim,
            "status": self.status,
            "supporting_sources": self.supporting_sources,
            "conflicting_sources": self.conflicting_sources,
            "confidence": self.confidence,
        }


@dataclass
class Citation:
    """Represents a verified citation linking back to source material."""

    id: int
    title: str
    url: str
    snippet: str = ""
    domain: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "url": self.url,
            "snippet": self.snippet,
            "domain": self.domain,
        }


@dataclass
class ResearchReport:
    """Represents the complete output of a multi-source research workflow."""

    query: str
    topic: str
    summary: str
    verified_claims: list[VerifiedClaim] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    confidence: float = 0.0
    uncertainties: list[str] = field(default_factory=list)
    is_time_sensitive: bool = False
    raw_articles: list[ExtractedArticle] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "topic": self.topic,
            "summary": self.summary,
            "verified_claims": [c.to_dict() for c in self.verified_claims],
            "citations": [c.to_dict() for c in self.citations],
            "sources": self.sources,
            "confidence": self.confidence,
            "uncertainties": self.uncertainties,
            "is_time_sensitive": self.is_time_sensitive,
            "articles_count": len(self.raw_articles),
        }

