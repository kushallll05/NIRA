"""Unit tests for Tavily credit tracking, monthly reset, and failover behavior."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from web.models import SearchQuery, SearchResultItem
from web.search_engine import WebSearchEngine
from web.search_providers import (
    BingSearchProvider,
    GoogleNewsRSSProvider,
    TavilySearchProvider,
)
from web.tavily_tracker import TavilyCreditTracker


@pytest.fixture
def temp_tracker(tmp_path: Path):
    """Fixture providing an isolated TavilyCreditTracker."""
    tracker_file = tmp_path / "tavily_credits.json"
    return TavilyCreditTracker(storage_path=tracker_file, default_limit=1000)


def test_tracker_initialization_and_status(temp_tracker):
    """Test initial tracker state and format of status summary."""
    assert temp_tracker.used == 0
    assert temp_tracker.limit == 1000
    assert temp_tracker.get_remaining_credits() == 1000
    assert temp_tracker.is_empty() is False
    assert temp_tracker.can_consume(1) is True

    summary = temp_tracker.get_status_summary()
    assert summary == "Tavily credits: 0 used / 1000 limit (1000 remaining)"


def test_credit_deduction_basic_and_advanced(temp_tracker):
    """Test credit deduction for basic (1 credit) and advanced (2 credits) searches."""
    remaining = temp_tracker.consume_credits(1)
    assert remaining == 999
    assert temp_tracker.used == 1
    assert temp_tracker.get_status_summary() == "Tavily credits: 1 used / 1000 limit (999 remaining)"

    # Advanced depth consumes 2 credits
    remaining2 = temp_tracker.consume_credits(2)
    assert remaining2 == 997
    assert temp_tracker.used == 3
    assert temp_tracker.get_status_summary() == "Tavily credits: 3 used / 1000 limit (997 remaining)"


def test_monthly_rollover_auto_reset(tmp_path: Path):
    """Test that when calendar month rolls over, used credits reset to 0."""
    tracker_file = tmp_path / "tavily_credits.json"

    # Pre-populate tracker file with previous month's usage
    old_data = {
        "month": "2026-10",
        "limit": 1000,
        "used": 450,
    }
    with open(tracker_file, "w", encoding="utf-8") as f:
        json.dump(old_data, f)

    tracker = TavilyCreditTracker(storage_path=tracker_file, default_limit=1000)

    # When accessed, if current month is e.g. 2026-11, it automatically resets
    data = tracker.load_data()
    assert data["month"] == tracker.current_month_key()
    assert data["used"] == 0
    assert tracker.used == 0
    assert tracker.get_remaining_credits() == 1000


def test_hitting_zero_credits_and_empty_notification(temp_tracker, capsys):
    """Test behavior when remaining credits reach 0."""
    temp_tracker.consume_credits(999)
    assert temp_tracker.get_remaining_credits() == 1
    assert temp_tracker.is_empty() is False

    # Consume last credit
    remaining = temp_tracker.consume_credits(1)
    assert remaining == 0
    assert temp_tracker.is_empty() is True
    assert temp_tracker.can_consume(1) is False

    # Check output notification
    captured = capsys.readouterr()
    assert "Tavily credits are empty (0/1000 remaining)" in captured.out


def test_mark_exhausted(temp_tracker, capsys):
    """Test marking credits exhausted upon API quota error."""
    temp_tracker.consume_credits(10)
    assert temp_tracker.get_remaining_credits() == 990

    temp_tracker.mark_exhausted()
    assert temp_tracker.is_empty() is True
    assert temp_tracker.get_remaining_credits() == 0

    captured = capsys.readouterr()
    assert "Tavily credits are empty (0/1000 remaining)" in captured.out


@patch("web.search_providers.requests.post")
def test_tavily_provider_credit_consumption_and_fallback_at_zero(mock_post, temp_tracker, capsys):
    """Test TavilySearchProvider deducts credits on success and stops when empty."""
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {
        "results": [
            {
                "title": "Tavily Result",
                "url": "https://example.com/tavily",
                "content": "Live snippet from Tavily",
                "published_date": "2026-11-23",
                "score": 0.99,
            }
        ]
    }
    mock_post.return_value = mock_resp

    provider = TavilySearchProvider(api_key="tvly-mock-key", tracker=temp_tracker)
    assert provider.is_available() is True

    # 1. Successful basic search consumes 1 credit
    query_basic = SearchQuery(query="karnataka tomato price", search_depth="basic")
    results = provider.search(query_basic)
    assert len(results) == 1
    assert results[0].title == "Tavily Result"
    assert temp_tracker.used == 1
    assert temp_tracker.get_remaining_credits() == 999

    # 2. Advanced search consumes 2 credits
    query_adv = SearchQuery(query="karnataka tomato price", search_depth="advanced")
    results_adv = provider.search(query_adv)
    assert len(results_adv) == 1
    assert temp_tracker.used == 3
    assert temp_tracker.get_remaining_credits() == 997

    # 3. Simulate credits reaching zero
    temp_tracker.mark_exhausted()
    assert provider.is_available() is False

    # Calling search with 0 credits returns [] and outputs warning
    empty_results = provider.search(query_basic)
    assert empty_results == []
    captured = capsys.readouterr()
    assert "Tavily credits are empty (0/1000 remaining)" in captured.out


@patch("web.search_providers.requests.post")
def test_tavily_quota_error_triggers_exhaustion(mock_post, temp_tracker, capsys):
    """Test that HTTP 429 quota error marks tracker as exhausted."""
    mock_resp = MagicMock()
    mock_resp.status_code = 429
    mock_resp.text = "Quota exceeded"
    mock_post.return_value = mock_resp

    provider = TavilySearchProvider(api_key="tvly-mock-key", tracker=temp_tracker)
    results = provider.search(SearchQuery(query="test query"))
    assert results == []
    assert temp_tracker.is_empty() is True
    assert temp_tracker.get_remaining_credits() == 0

    captured = capsys.readouterr()
    assert "Tavily credits are empty (0/1000 remaining)" in captured.out


def test_search_engine_fallback_when_tavily_credits_empty(temp_tracker):
    """Test that WebSearchEngine automatically falls back to secondary providers when Tavily is empty."""
    # Empty out Tavily credits
    temp_tracker.mark_exhausted()

    tavily_prov = TavilySearchProvider(api_key="tvly-mock", tracker=temp_tracker)
    assert tavily_prov.is_available() is False

    # Mock secondary provider (Google News RSS)
    news_prov = MagicMock(spec=GoogleNewsRSSProvider)
    news_prov.name = "google_news"
    news_prov.is_available.return_value = True
    news_prov.search.return_value = [
        SearchResultItem(
            title="News Fallback Hit",
            url="https://example.com/news",
            snippet="Snippet from news fallback",
            provider="google_news",
        )
    ]

    engine = WebSearchEngine(providers=[tavily_prov, news_prov])
    results = engine.search("nvidia updates")

    assert len(results) == 1
    assert results[0].title == "News Fallback Hit"
    assert results[0].provider == "google_news"


@patch("web.search_providers.requests.post")
def test_search_engine_fallback_when_tavily_api_fails(mock_post, temp_tracker):
    """Test that WebSearchEngine automatically falls back when Tavily throws API/network failure."""
    # Tavily API throws connection error
    mock_post.side_effect = Exception("Connection refused / API timeout")

    tavily_prov = TavilySearchProvider(api_key="tvly-mock", tracker=temp_tracker)
    assert tavily_prov.is_available() is True

    bing_prov = MagicMock(spec=BingSearchProvider)
    bing_prov.name = "bing"
    bing_prov.is_available.return_value = True
    bing_prov.search.return_value = [
        SearchResultItem(
            title="Bing Fallback Hit",
            url="https://example.com/bing",
            snippet="Snippet from bing fallback",
            provider="bing",
        )
    ]

    engine = WebSearchEngine(providers=[tavily_prov, bing_prov])
    results = engine.search("nvidia earnings")

    assert len(results) == 1
    assert results[0].title == "Bing Fallback Hit"
    assert results[0].provider == "bing"
    # Credits were NOT deducted because search failed
    assert temp_tracker.used == 0


def test_direct_tavily_credit_conversation_response(tmp_path):
    """Test that asking 'how many tavily credit is left with me?' directly returns the balance."""
    from cognition.engine import CognitiveEngine
    from conversation.manager import ConversationManager
    from memory.formation import MemoryFormation
    from memory.manager import MemoryManager
    from memory.store import MemoryStore

    mock_model = MagicMock()
    memory = MemoryManager(store=MemoryStore(database_path=str(tmp_path / "mem.db")))
    engine = CognitiveEngine(
        model=mock_model,
        conversation=ConversationManager(),
        memory=memory,
        memory_formation=MemoryFormation(memory=memory),
    )

    resp = engine.respond("how many tavily credit is left with me?")
    assert "Tavily credits left" in resp
    assert "monthly limit" in resp
    # Model should not have been called because it was resolved directly
    mock_model.generate.assert_not_called()



