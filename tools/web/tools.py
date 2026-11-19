"""Web Intelligence tools registered in NIRA ToolRegistry."""

from __future__ import annotations

from typing import Any

from tools.base import Tool
from tools.result import ToolResult
from web.content_extractor import ContentExtractor
from web.models import SearchQuery
from web.page_fetcher import PageFetcher
from web.research_engine import WebResearchEngine
from web.search_engine import WebSearchEngine
from web.source_verifier import SourceVerifier


class WebSearchTool(Tool):
    """Search the web across multiple providers and return structured hits."""

    name = "web.search"
    description = (
        "Execute a web search using configured providers (Brave, Tavily, SerpAPI, Bing, DuckDuckGo) "
        "and return ranked titles, URLs, and snippets."
    )
    risk_level = "safe"

    argument_schema = {
        "query": "string",
    }
    optional_arguments = {"max_results", "force_refresh"}

    def __init__(self, search_engine: WebSearchEngine) -> None:
        self.search_engine = search_engine

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        query = arguments.get("query")
        if not query or not isinstance(query, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'query' must be a non-empty string.",
            )

        max_results = int(arguments.get("max_results", 5))
        force_refresh = bool(arguments.get("force_refresh", False))

        try:
            results = self.search_engine.search(
                query=query.strip(),
                max_results=max_results,
                force_refresh=force_refresh,
            )
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Found {len(results)} search results for '{query}'.",
                data={"results": [r.to_dict() for r in results]},
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Web search failed: {exc}",
            )


class WebOpenUrlTool(Tool):
    """Retrieve and read webpage content directly without requiring a browser window."""

    name = "web.open_url"
    description = "Fetch and parse article content from a web URL, returning clean readable text and metadata."
    risk_level = "safe"

    argument_schema = {
        "url": "string",
    }
    optional_arguments = {"max_chars"}

    def __init__(self, page_fetcher: PageFetcher, content_extractor: ContentExtractor) -> None:
        self.page_fetcher = page_fetcher
        self.content_extractor = content_extractor

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        url = arguments.get("url")
        if not url or not isinstance(url, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'url' must be a non-empty string.",
            )

        max_chars = int(arguments.get("max_chars", 25_000))

        try:
            page = self.page_fetcher.fetch(url.strip())
            if not page.is_success:
                return ToolResult(
                    success=False,
                    tool_name=self.name,
                    error=page.error or f"Failed to fetch {url}",
                )

            article = self.content_extractor.extract(page, url=url.strip(), max_chars=max_chars)
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Successfully extracted content from '{article.title}'.",
                data=article.to_dict(),
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to open URL '{url}': {exc}",
            )


class WebExtractContentTool(Tool):
    """Extract clean article content and metadata from raw HTML."""

    name = "web.extract_content"
    description = "Extract main article text, metadata, and clean boilerplate from provided HTML content."
    risk_level = "safe"

    argument_schema = {
        "html_content": "string",
    }
    optional_arguments = {"url", "max_chars"}

    def __init__(self, content_extractor: ContentExtractor) -> None:
        self.content_extractor = content_extractor

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        raw_html = arguments.get("html_content")
        if not raw_html or not isinstance(raw_html, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'html_content' must be a non-empty string.",
            )

        url = arguments.get("url", "")
        max_chars = int(arguments.get("max_chars", 25_000))

        try:
            article = self.content_extractor.extract(raw_html, url=url, max_chars=max_chars)
            return ToolResult(
                success=True,
                tool_name=self.name,
                message="HTML content successfully parsed and screened.",
                data=article.to_dict(),
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Extraction failed: {exc}",
            )


class WebResearchTool(Tool):
    """End-to-end multi-source research tool."""

    name = "web.research"
    description = (
        "Perform comprehensive multi-source online research on a topic, extract readable articles, "
        "verify claims, and return a grounded report with citations."
    )
    risk_level = "safe"

    argument_schema = {
        "topic": "string",
    }
    optional_arguments = {"query", "max_sources", "force_refresh"}

    def __init__(self, research_engine: WebResearchEngine) -> None:
        self.research_engine = research_engine

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        topic = arguments.get("topic")
        if not topic or not isinstance(topic, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'topic' must be a non-empty string.",
            )

        query = arguments.get("query")
        max_sources = int(arguments.get("max_sources", 4))
        force_refresh = bool(arguments.get("force_refresh", False))

        try:
            report = self.research_engine.research(
                query=query or topic,
                topic=topic,
                max_sources=max_sources,
                force_refresh=force_refresh,
            )
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Research completed on '{topic}'.",
                data=report.to_dict(),
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Research failed for '{topic}': {exc}",
            )


class WebFindInformationTool(Tool):
    """Fast targeted fact finding tool."""

    name = "web.find_information"
    description = "Quickly search the web and extract targeted answers for a specific informational query."
    risk_level = "safe"

    argument_schema = {
        "query": "string",
    }
    optional_arguments = {"max_sources"}

    def __init__(self, research_engine: WebResearchEngine) -> None:
        self.research_engine = research_engine

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        query = arguments.get("query")
        if not query or not isinstance(query, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'query' must be a non-empty string.",
            )

        max_sources = int(arguments.get("max_sources", 3))

        try:
            report = self.research_engine.research(
                query=query,
                max_sources=max_sources,
            )
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Information retrieved for '{query}'.",
                data={
                    "query": query,
                    "answer": report.summary,
                    "citations": [c.to_dict() for c in report.citations],
                    "confidence": report.confidence,
                },
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Find information failed: {exc}",
            )


class WebCompareSourcesTool(Tool):
    """Compare reporting and claims across multiple web sources."""

    name = "web.compare_sources"
    description = "Compare coverage and determine consensus or discrepancies across different online sources."
    risk_level = "safe"

    argument_schema = {
        "topic": "string",
    }
    optional_arguments = {"urls"}

    def __init__(self, research_engine: WebResearchEngine, verifier: SourceVerifier) -> None:
        self.research_engine = research_engine
        self.verifier = verifier

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        topic = arguments.get("topic")
        if not topic or not isinstance(topic, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'topic' must be a non-empty string.",
            )

        try:
            report = self.research_engine.research(query=topic, max_sources=5)
            confidence, corroborations, uncertainties = self.verifier.verify_articles(report.raw_articles)
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Source comparison completed for '{topic}'.",
                data={
                    "topic": topic,
                    "corroborations": corroborations,
                    "uncertainties": uncertainties,
                    "confidence": confidence,
                    "sources_analyzed": [a.url for a in report.raw_articles],
                },
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Source comparison failed: {exc}",
            )


class WebGetPageMetadataTool(Tool):
    """Extract metadata (title, author, pub date, canonical URL) from a webpage."""

    name = "web.get_page_metadata"
    description = "Inspect a web URL and extract publication metadata without loading the full text."
    risk_level = "safe"

    argument_schema = {
        "url": "string",
    }

    def __init__(self, page_fetcher: PageFetcher, content_extractor: ContentExtractor) -> None:
        self.page_fetcher = page_fetcher
        self.content_extractor = content_extractor

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        url = arguments.get("url")
        if not url or not isinstance(url, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'url' must be a non-empty string.",
            )

        try:
            page = self.page_fetcher.fetch(url.strip())
            if not page.is_success:
                return ToolResult(
                    success=False,
                    tool_name=self.name,
                    error=page.error or f"Failed to fetch {url}",
                )

            title = self.content_extractor.extract_title(page.html_content)
            author = self.content_extractor.extract_author(page.html_content)
            pub_date = self.content_extractor.extract_publication_date(page.html_content)
            canonical = self.content_extractor.extract_canonical_url(page.html_content, base_url=url)

            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Metadata retrieved for '{url}'.",
                data={
                    "url": url,
                    "title": title,
                    "author": author,
                    "published_date": pub_date,
                    "canonical_url": canonical,
                    "status_code": page.status_code,
                },
                verified=True,
            )
        except Exception as exc:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Metadata retrieval failed: {exc}",
            )

