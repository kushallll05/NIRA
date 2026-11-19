"""Unit tests for the Web Intelligence tool suite (web.*)."""

from unittest.mock import MagicMock
import pytest

from tools.registry import ToolRegistry
from tools.web.tools import (
    WebCompareSourcesTool,
    WebExtractContentTool,
    WebFindInformationTool,
    WebGetPageMetadataTool,
    WebOpenUrlTool,
    WebResearchTool,
    WebSearchTool,
)
from web.content_extractor import ContentExtractor
from web.models import ExtractedArticle, FetchedPage, ResearchReport, SearchResultItem
from web.page_fetcher import PageFetcher
from web.research_engine import WebResearchEngine
from web.search_engine import WebSearchEngine
from web.source_verifier import SourceVerifier


def test_web_search_tool():
    mock_engine = MagicMock(spec=WebSearchEngine)
    mock_engine.search.return_value = [
        SearchResultItem(title="Title 1", url="https://example.com/1", snippet="Snip 1")
    ]

    tool = WebSearchTool(search_engine=mock_engine)
    assert tool.name == "web.search"

    res = tool.execute({"query": "quantum computing"})
    assert res.success is True
    assert "results" in res.data
    assert len(res.data["results"]) == 1
    assert res.data["results"][0]["title"] == "Title 1"


def test_web_open_url_tool():
    mock_fetcher = MagicMock(spec=PageFetcher)
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://example.com/article",
        status_code=200,
        html_content="<article><h1>Headline</h1><p>Important article text.</p></article>",
    )
    mock_extractor = ContentExtractor()

    tool = WebOpenUrlTool(page_fetcher=mock_fetcher, content_extractor=mock_extractor)
    assert tool.name == "web.open_url"

    res = tool.execute({"url": "https://example.com/article"})
    assert res.success is True
    assert res.data["title"] == "Headline"
    assert "Important article text." in res.data["text"]


def test_web_extract_content_tool():
    extractor = ContentExtractor()
    tool = WebExtractContentTool(content_extractor=extractor)
    assert tool.name == "web.extract_content"

    res = tool.execute({"html_content": "<title>Page Title</title><p>Content paragraph.</p>"})
    assert res.success is True
    assert res.data["title"] == "Page Title"
    assert "Content paragraph." in res.data["text"]


def test_web_research_tool():
    mock_research = MagicMock(spec=WebResearchEngine)
    mock_research.research.return_value = ResearchReport(
        query="nvidia data leak",
        topic="nvidia data leak",
        summary="A verified data breach occurred in 2022 by Lapsus$ group.",
        confidence=0.88,
        sources=["https://reuters.com/nvidia-breach"],
    )

    tool = WebResearchTool(research_engine=mock_research)
    assert tool.name == "web.research"

    res = tool.execute({"topic": "nvidia data leak"})
    assert res.success is True
    assert res.data["topic"] == "nvidia data leak"
    assert "Lapsus$" in res.data["summary"]


def test_web_find_information_tool():
    mock_research = MagicMock(spec=WebResearchEngine)
    mock_research.research.return_value = ResearchReport(
        query="latest python version",
        topic="latest python version",
        summary="Python 3.12 is the latest major release.",
        confidence=0.9,
    )

    tool = WebFindInformationTool(research_engine=mock_research)
    assert tool.name == "web.find_information"

    res = tool.execute({"query": "latest python version"})
    assert res.success is True
    assert "Python 3.12" in res.data["answer"]


def test_web_compare_sources_tool():
    mock_research = MagicMock(spec=WebResearchEngine)
    mock_art = ExtractedArticle(
        url="https://reuters.com/story",
        title="Reuters Story",
        text="Official confirmation of event.",
    )
    mock_research.research.return_value = ResearchReport(
        query="merger news",
        topic="merger news",
        summary="Companies agreed to merge.",
        raw_articles=[mock_art],
    )
    verifier = SourceVerifier()

    tool = WebCompareSourcesTool(research_engine=mock_research, verifier=verifier)
    assert tool.name == "web.compare_sources"

    res = tool.execute({"topic": "merger news"})
    assert res.success is True
    assert "corroborations" in res.data
    assert "uncertainties" in res.data


def test_web_get_page_metadata_tool():
    mock_fetcher = MagicMock(spec=PageFetcher)
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://tech.example.com/item",
        status_code=200,
        html_content="<head><title>Meta Item</title><meta name='author' content='Jane Doe'/></head><body></body>",
    )
    extractor = ContentExtractor()

    tool = WebGetPageMetadataTool(page_fetcher=mock_fetcher, content_extractor=extractor)
    assert tool.name == "web.get_page_metadata"

    res = tool.execute({"url": "https://tech.example.com/item"})
    assert res.success is True
    assert res.data["title"] == "Meta Item"
    assert res.data["author"] == "Jane Doe"


def test_registry_integration():
    registry = ToolRegistry()
    mock_search = MagicMock(spec=WebSearchEngine)
    mock_fetcher = MagicMock(spec=PageFetcher)
    mock_extractor = MagicMock(spec=ContentExtractor)
    mock_research = MagicMock(spec=WebResearchEngine)
    mock_verifier = MagicMock(spec=SourceVerifier)

    tools = [
        WebSearchTool(mock_search),
        WebOpenUrlTool(mock_fetcher, mock_extractor),
        WebExtractContentTool(mock_extractor),
        WebResearchTool(mock_research),
        WebFindInformationTool(mock_research),
        WebCompareSourcesTool(mock_research, mock_verifier),
        WebGetPageMetadataTool(mock_fetcher, mock_extractor),
    ]

    for t in tools:
        registry.register(t)

    assert registry.has("web.search")
    assert registry.has("web.open_url")
    assert registry.has("web.extract_content")
    assert registry.has("web.research")
    assert registry.has("web.find_information")
    assert registry.has("web.compare_sources")
    assert registry.has("web.get_page_metadata")

