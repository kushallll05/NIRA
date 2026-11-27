"""Unit tests for WebResearchEngine, RelevanceRanker, SourceVerifier, CitationManager, and Summarizer."""

from unittest.mock import MagicMock

from web.citation_manager import CitationManager
from web.content_extractor import ContentExtractor
from web.models import ExtractedArticle, FetchedPage, SearchResultItem
from web.page_fetcher import PageFetcher
from web.relevance_ranker import RelevanceRanker
from web.research_engine import WebResearchEngine
from web.search_engine import WebSearchEngine
from web.source_verifier import SourceVerifier
from web.summarizer import GroundedSummarizer


def test_should_research_classification():
    engine = WebResearchEngine()
    assert engine.should_research("What are the latest AI developments from the past 14 days?") is True
    assert engine.should_research("What's happening with NVIDIA?") is True
    assert engine.should_research("what is the case happening of the nvidia guy") is True
    assert engine.should_research("Who won yesterday's match?") is True
    assert engine.should_research("Explain how a neural network works") is False
    assert engine.should_research("Explain the concept of photosynthesis") is False


def test_relevance_ranker():
    ranker = RelevanceRanker()
    items = [
        SearchResultItem(
            title="Spam Site with irrelevant content",
            url="https://spam.com/junk",
            snippet="Buy cheap stuff online",
        ),
        SearchResultItem(
            title="Quantum Computers and Qubits",
            url="https://example.com/quantum",
            snippet="Explanation of superposition and quantum mechanics.",
        ),
        SearchResultItem(
            title="Unrelated Recipe",
            url="https://cooking.com/pasta",
            snippet="How to make delicious pasta.",
        ),
    ]

    ranked = ranker.rank_search_results("quantum computers qubits", items)
    # Spam domain filtered out
    assert all(r.domain != "spam.com" for r in ranked)
    # Quantum item ranked highest
    assert ranked[0].title == "Quantum Computers and Qubits"
    assert ranked[0].score > 0.3


def test_source_verifier():
    verifier = SourceVerifier()

    score_gov, cat_gov = verifier.assess_source_reputation("https://nist.gov/quantum")
    assert cat_gov == "institutional"
    assert score_gov >= 0.9

    score_reuters, cat_reuters = verifier.assess_source_reputation("https://www.reuters.com/tech/nvidia-news")
    assert cat_reuters == "established_press_or_vendor"
    assert score_reuters >= 0.85

    score_reddit, cat_reddit = verifier.assess_source_reputation("https://www.reddit.com/r/technology")
    assert cat_reddit == "social_or_blog"
    assert score_reddit <= 0.5

    assert verifier.assess_claim_status("The defendant was alleged to have stolen trade secrets.") == "alleged"
    assert verifier.assess_claim_status("The company officially released version 3.0 today.") == "verified"
    assert verifier.assess_claim_status("In my opinion, this was a poor strategic move.") == "opinion"


def test_citation_manager():
    mgr = CitationManager()
    c1 = mgr.add_source(
        url="https://example.com/quantum",
        title="Quantum Intro",
        snippet="Qubits are in superposition.",
    )
    assert c1.id == 1
    assert mgr.get_citation_tag("https://example.com/quantum") == "[1]"

    # Adding duplicate URL returns same ID
    c1_again = mgr.add_source(url="https://example.com/quantum", title="Another Title")
    assert c1_again.id == 1
    assert len(mgr.citations) == 1

    c2 = mgr.add_source(url="https://nature.com/article1", title="Nature Quantum Paper")
    assert c2.id == 2

    footer = mgr.format_citations_footer()
    assert "Sources:" in footer
    assert "[1] Quantum Intro — https://example.com/quantum" in footer
    assert "[2] Nature Quantum Paper — https://nature.com/article1" in footer


def test_grounded_summarizer():
    summarizer = GroundedSummarizer()
    articles = [
        ExtractedArticle(
            url="https://example.com/article",
            title="NVIDIA Trade Secret Allegations",
            text="A former engineer was indicted in federal court for allegedly stealing proprietary schematics. NVIDIA stated they are cooperating with investigators. The trial is scheduled for late 2026.",
            word_count=28,
        )
    ]
    summary = summarizer.summarize("nvidia trade secret lawsuit", articles)
    assert "indicted" in summary.lower() or "allegedly" in summary.lower() or "nvidia" in summary.lower()
    # Ensure no generic filler
    assert "as of my last update" not in summary.lower()
    assert "if you have more details" not in summary.lower()


def test_web_research_engine_end_to_end():
    mock_search = MagicMock(spec=WebSearchEngine)
    mock_search.search.return_value = [
        SearchResultItem(
            title="Quantum Computing Guide",
            url="https://ibm.com/quantum/guide",
            snippet="IBM's guide to quantum processors and superposition.",
        ),
        SearchResultItem(
            title="MIT Quantum Overview",
            url="https://mit.edu/research/quantum",
            snippet="MIT research on quantum algorithms and fault tolerance.",
        ),
    ]

    mock_fetcher = MagicMock(spec=PageFetcher)
    mock_fetcher.fetch.side_effect = [
        FetchedPage(
            url="https://ibm.com/quantum/guide",
            status_code=200,
            html_content="<article><h1>Quantum Computing Guide</h1><p>Quantum computers process information using qubits in superposition.</p></article>",
        ),
        FetchedPage(
            url="https://mit.edu/research/quantum",
            status_code=200,
            html_content="<article><h1>MIT Quantum Overview</h1><p>MIT researchers have demonstrated fault-tolerant quantum error correction.</p></article>",
        ),
    ]

    engine = WebResearchEngine(
        search_engine=mock_search,
        page_fetcher=mock_fetcher,
        content_extractor=ContentExtractor(),
        ranker=RelevanceRanker(),
        verifier=SourceVerifier(),
        summarizer=GroundedSummarizer(),
    )

    report = engine.research("how quantum computers work")

    assert report.topic == "how quantum computers work"
    assert len(report.citations) == 2
    assert report.confidence > 0.6
    assert len(report.raw_articles) == 2
    assert "qubits" in report.summary.lower() or "quantum" in report.summary.lower()


def test_self_status_and_personal_queries_never_trigger_research():
    engine = WebResearchEngine()
    assert engine.should_research("whats ur current status") is False
    assert engine.should_research("what is your current status?") is False
    assert engine.should_research("how are you today?") is False
    assert engine.should_research("what is my current password") is False
    assert engine.should_research("current status") is False


def test_background_search_never_opens_visible_browser_fallback():
    mock_search = MagicMock(spec=WebSearchEngine)
    mock_search.search.return_value = [
        SearchResultItem(
            title="Blocked Cloudflare Site",
            url="https://manager-tools.com/article",
            snippet="Fallback snippet information about leadership.",
        )
    ]
    mock_fetcher = MagicMock(spec=PageFetcher)
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://manager-tools.com/article",
        status_code=403,
        html_content="",
        error="HTTP 403",
    )
    mock_fallback = MagicMock()
    mock_fallback.is_available.return_value = True

    engine = WebResearchEngine(
        search_engine=mock_search,
        page_fetcher=mock_fetcher,
        browser_fallback=mock_fallback,
    )
    report = engine.research("leadership guidance")
    mock_fallback.fetch.assert_not_called()
    assert "leadership" in report.summary.lower()


def test_nira_core_status_chat_never_launches_browser(tmp_path):
    from core.nira import NiraCore
    from memory.store import MemoryStore

    class DummyModel:
        def generate(self, prompt, system_prompt=None):
            return "All systems operational."

    core = NiraCore(model=DummyModel(), memory_store=MemoryStore(database_path=str(tmp_path / "m.db")))
    core.browser_controller = MagicMock()
    core.web_research_engine.research = MagicMock()

    tokens = []
    resp = core.chat_stream("whats ur current status", tokens.append)
    assert "operational" in resp.lower()
    core.web_research_engine.research.assert_not_called()
    core.browser_controller.open.assert_not_called()
    assert len(core.runtime.goals.list_goals()) == 0

