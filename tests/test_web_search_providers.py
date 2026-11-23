"""Tests for Web Intelligence search providers, cache, and search engine."""

from unittest.mock import MagicMock, patch
import pytest

from web.cache import WebCache
from web.models import SearchQuery, SearchResultItem
from web.search_engine import WebSearchEngine
from web.search_providers import (
    BingSearchProvider,
    BraveSearchProvider,
    DuckDuckGoProvider,
    GoogleNewsRSSProvider,
    SerpAPISearchProvider,
    TavilySearchProvider,
)


def test_search_models():
    sq = SearchQuery(query="quantum computing", max_results=3)
    assert sq.query == "quantum computing"
    assert sq.max_results == 3
    d = sq.to_dict()
    assert d["query"] == "quantum computing"

    item = SearchResultItem(
        title="Quantum Intro",
        url="https://example.com/quantum",
        snippet="Intro to qubits.",
        provider="test",
    )
    assert item.domain == "example.com"
    item_dict = item.to_dict()
    assert item_dict["domain"] == "example.com"


def test_web_cache():
    cache = WebCache()
    items = [
        SearchResultItem(title="Title 1", url="https://example.com/1", snippet="Snip 1")
    ]
    cache.set_search("test query", items, ttl_seconds=10)
    retrieved = cache.get_search("test query")
    assert retrieved is not None
    assert len(retrieved) == 1
    assert retrieved[0].title == "Title 1"

    # Normalized query check
    retrieved2 = cache.get_search("  TEST QUERY  ")
    assert retrieved2 is not None


@patch("web.search_providers.requests.get")
def test_brave_search_provider(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "web": {
            "results": [
                {
                    "title": "Brave Hit 1",
                    "url": "https://brave.com/1",
                    "description": "Brave snippet 1",
                    "page_age": "2026-01-01",
                }
            ]
        }
    }
    mock_get.return_value = mock_resp

    provider = BraveSearchProvider(api_key="mock_key")
    assert provider.is_available() is True

    results = provider.search(SearchQuery(query="test"))
    assert len(results) == 1
    assert results[0].title == "Brave Hit 1"
    assert results[0].url == "https://brave.com/1"
    assert results[0].provider == "brave"


@patch("web.search_providers.requests.post")
def test_tavily_search_provider(mock_post):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "results": [
            {
                "title": "Tavily Hit 1",
                "url": "https://tavily.com/1",
                "content": "Tavily content 1",
                "published_date": "2026-02-01",
                "score": 0.95,
            }
        ]
    }
    mock_post.return_value = mock_resp

    provider = TavilySearchProvider(api_key="mock_tavily")
    assert provider.is_available() is True

    results = provider.search(SearchQuery(query="test"))
    assert len(results) == 1
    assert results[0].title == "Tavily Hit 1"
    assert results[0].provider == "tavily"
    assert results[0].score == 0.95


@patch("web.search_providers.requests.get")
def test_serpapi_search_provider(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "organic_results": [
            {
                "title": "SerpAPI Hit 1",
                "link": "https://google.com/1",
                "snippet": "Google snippet 1",
                "date": "2026-03-01",
            }
        ]
    }
    mock_get.return_value = mock_resp

    provider = SerpAPISearchProvider(api_key="mock_serp")
    assert provider.is_available() is True

    results = provider.search(SearchQuery(query="test"))
    assert len(results) == 1
    assert results[0].title == "SerpAPI Hit 1"


@patch("web.search_providers.requests.get")
def test_bing_search_provider(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "webPages": {
            "value": [
                {
                    "name": "Bing Hit 1",
                    "url": "https://bing.com/1",
                    "snippet": "Bing snippet 1",
                    "datePublished": "2026-04-01",
                }
            ]
        }
    }
    mock_get.return_value = mock_resp

    provider = BingSearchProvider(api_key="mock_bing")
    assert provider.is_available() is True

    results = provider.search(SearchQuery(query="test"))
    assert len(results) == 1
    assert results[0].title == "Bing Hit 1"


def test_duckduckgo_parsing():
    provider = DuckDuckGoProvider()
    raw_html = """
    <div class="result result__body">
        <a class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Ftarget&amp;rut=1">
            Example <b>Target</b>
        </a>
        <a class="result__snippet" href="#">This is an example snippet.</a>
    </div>
    """
    results = provider._parse_html(raw_html, max_results=5)
    assert len(results) == 1
    assert results[0].title == "Example Target"
    assert results[0].url == "https://example.com/target"
    assert results[0].snippet == "This is an example snippet."


def test_search_engine_cascade_and_failover():
    # Provider 1 fails with exception
    p1 = MagicMock(spec=BraveSearchProvider)
    p1.is_available.return_value = True
    p1.search.side_effect = Exception("API rate limit")

    # Provider 2 succeeds
    p2 = MagicMock(spec=DuckDuckGoProvider)
    p2.is_available.return_value = True
    p2.search.return_value = [
        SearchResultItem(
            title="DDG Hit",
            url="https://example.org/news",
            snippet="News report",
            provider="duckduckgo",
        )
    ]

    engine = WebSearchEngine(providers=[p1, p2])
    results = engine.search("nvidia news")

    assert len(results) == 1
    assert results[0].title == "DDG Hit"
    assert results[0].provider == "duckduckgo"

    # Check cache was populated
    cached = engine.cache.get_search("nvidia news")
    assert cached is not None
    assert len(cached) == 1


@patch("web.search_providers.requests.get")
def test_google_news_rss_provider(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.content = b"""<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0">
      <channel>
        <title>Google News</title>
        <item>
          <title>Tomato prices hit record in Karnataka</title>
          <link>https://news.google.com/articles/123</link>
          <description>&lt;p&gt;Tomato prices reached Rs 100/kg in markets.&lt;/p&gt;</description>
          <pubDate>Mon, 23 Nov 2026 12:00:00 GMT</pubDate>
        </item>
      </channel>
    </rss>
    """
    mock_get.return_value = mock_resp

    provider = GoogleNewsRSSProvider()
    assert provider.is_available() is True

    results = provider.search(SearchQuery(query="price of tomato"))
    assert len(results) == 1
    assert results[0].title == "Tomato prices hit record in Karnataka"
    assert results[0].url == "https://news.google.com/articles/123"
    assert "Tomato prices reached Rs 100/kg" in results[0].snippet
    assert results[0].provider == "google_news"


@patch("web.search_providers.requests.get")
def test_bing_public_fallback(mock_get):
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = """
    <html><body>
    <li class="b_algo">
      <h2><a href="https://example.com/item1">Example Result Title</a></h2>
      <p>This is an example snippet text from public Bing search.</p>
    </li>
    </body></html>
    """
    mock_get.return_value = mock_resp

    provider = BingSearchProvider()  # no api_key
    assert provider.is_available() is True

    results = provider.search(SearchQuery(query="test query"))
    assert len(results) == 1
    assert results[0].title == "Example Result Title"
    assert results[0].url == "https://example.com/item1"
    assert "example snippet text" in results[0].snippet
    assert results[0].provider == "bing"


