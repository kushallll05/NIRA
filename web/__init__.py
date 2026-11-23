"""NIRA Web Intelligence Subsystem.

Provides autonomous web search, page retrieval, content extraction,
multi-source verification, relevance ranking, and grounded research reporting.
"""

from web.browser_fallback import BrowserFallbackFetcher
from web.cache import WebCache
from web.citation_manager import CitationManager
from web.content_extractor import ContentExtractor
from web.models import (
    Citation,
    ExtractedArticle,
    FetchedPage,
    ResearchReport,
    SearchQuery,
    SearchResultItem,
    VerifiedClaim,
)
from web.page_fetcher import PageFetcher
from web.relevance_ranker import RelevanceRanker
from web.research_engine import WebResearchEngine
from web.search_engine import WebSearchEngine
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
from web.source_verifier import SourceVerifier
from web.summarizer import GroundedSummarizer
from web.tavily_tracker import TavilyCreditTracker

__all__ = [
    "BingSearchProvider",
    "BraveSearchProvider",
    "BrowserFallbackFetcher",
    "BrowserSearchProviderFallback",
    "Citation",
    "CitationManager",
    "ContentExtractor",
    "DuckDuckGoProvider",
    "ExtractedArticle",
    "FetchedPage",
    "GoogleNewsRSSProvider",
    "GroundedSummarizer",
    "PageFetcher",
    "RelevanceRanker",
    "ResearchReport",
    "SearchProvider",
    "SearchQuery",
    "SearchResultItem",
    "SerpAPISearchProvider",
    "SourceVerifier",
    "TavilyCreditTracker",
    "TavilySearchProvider",
    "VerifiedClaim",
    "WebCache",
    "WebResearchEngine",
    "WebSearchEngine",
]

