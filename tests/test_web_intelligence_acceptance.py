"""Comprehensive integration tests validating the 10 Acceptance Scenarios for NIRA Web Intelligence."""

from unittest.mock import MagicMock, patch
import pytest

from cognition.model import LanguageModel
from core.nira import NiraCore
from memory.store import MemoryStore
from web.models import ExtractedArticle, FetchedPage, ResearchReport, SearchQuery, SearchResultItem
from web.research_engine import WebResearchEngine
from web.search_engine import WebSearchEngine
from web.source_verifier import SourceVerifier


class MockTestModel(LanguageModel):
    def __init__(self, response_text: str = "Test response.") -> None:
        self.response_text = response_text
        self.last_prompt = ""

    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        self.last_prompt = prompt
        return self.response_text


# --- Scenario 1: Current events question triggers web search & citations ---
def test_scenario_1_current_events_triggers_research_and_citations():
    mock_engine = MagicMock(spec=WebResearchEngine)
    mock_engine.should_research.return_value = True
    mock_engine.research.return_value = ResearchReport(
        query="What are the latest AI developments from the past 14 days?",
        topic="latest AI developments from the past 14 days",
        summary="Several major models were released this week including updated reasoning frameworks.",
        confidence=0.9,
        sources=["https://reuters.com/tech/ai-developments"],
    )

    core = NiraCore(model=MockTestModel())
    core.cognitive_engine.research_engine = mock_engine

    resp = core.chat("What are the latest AI developments from the past 14 days?")
    assert mock_engine.research.called
    assert "Verified Real-Time Web Knowledge" in core.model.last_prompt


# --- Scenario 2: Stable conceptual question answered without web search ---
def test_scenario_2_stable_conceptual_question_skips_search():
    core = NiraCore(model=MockTestModel("Neural networks consist of input, hidden, and output layers."))
    mock_engine = MagicMock(spec=WebResearchEngine)
    mock_engine.should_research.return_value = False
    core.cognitive_engine.research_engine = mock_engine

    resp = core.chat("Explain how a neural network works")
    assert not mock_engine.research.called
    assert "Neural networks consist" in resp


# --- Scenario 3: Ambiguous question regarding 'nvidia guy' ---
def test_scenario_3_ambiguous_question_identifies_topic_and_facts():
    core = NiraCore(model=MockTestModel("I don't have specific details as of my last update."))
    mock_engine = MagicMock(spec=WebResearchEngine)
    mock_engine.should_research.return_value = True
    mock_engine.research.return_value = ResearchReport(
        query="what is the case happening of the nvidia guy",
        topic="nvidia trade secrets case",
        summary="A former engineer (Mohammad Moniruzzaman) was indicted for allegedly stealing trade secrets from Valeo to NVIDIA.",
        confidence=0.88,
        sources=["https://bloomberg.com/news/nvidia-valeo-case"],
    )
    core.cognitive_engine.research_engine = mock_engine

    resp = core.chat("what is the case happening of the nvidia guy")
    assert "Mohammad Moniruzzaman" in resp or "allegedly" in resp or "trade secrets" in resp
    # Refusal trope was intercepted and replaced with verified facts
    assert "as of my last update" not in resp.lower()


# --- Scenario 4: Direct URL request fetches and explains content ---
def test_scenario_4_direct_url_request():
    mock_fetcher = MagicMock()
    mock_fetcher.fetch.return_value = FetchedPage(
        url="https://docs.python.org/3/whatsnew/3.12.html",
        status_code=200,
        html_content="<article><h1>What's New in Python 3.12</h1><p>Python 3.12 introduces isolated subinterpreters and enhanced error messages.</p></article>",
    )
    core = NiraCore(model=MockTestModel())
    core.web_page_fetcher = mock_fetcher
    tool = core.tool_registry.get("web.open_url")
    tool.page_fetcher = mock_fetcher
    result = tool.execute({"url": "https://docs.python.org/3/whatsnew/3.12.html"})

    assert result.success is True
    assert "Python 3.12 introduces" in result.data["text"]
    assert result.data["title"] == "What's New in Python 3.12"


# --- Scenario 5: Search provider priority and failover ---
def test_scenario_5_provider_priority_and_failover():
    p1 = MagicMock()
    p1.is_available.return_value = True
    p1.search.side_effect = Exception("API rate limit exceeded")

    p2 = MagicMock()
    p2.is_available.return_value = True
    p2.search.return_value = [
        SearchResultItem(
            title="Fallback Search Hit",
            url="https://example.com/fallback",
            snippet="Successful fallback snippet.",
            provider="fallback_provider",
        )
    ]

    engine = WebSearchEngine(providers=[p1, p2])
    results = engine.search("test failover query")

    assert len(results) == 1
    assert results[0].provider == "fallback_provider"
    assert results[0].title == "Fallback Search Hit"


# --- Scenario 6: JS-heavy website uses Playwright fallback ---
def test_scenario_6_js_heavy_browser_fallback():
    mock_controller = MagicMock()
    mock_controller.open.return_value = MagicMock(success=True)
    mock_controller._page = None
    mock_controller.read_page.return_value = MagicMock(
        success=True,
        data={
            "url": "https://spa-app.example.com",
            "title": "Interactive React App",
            "text": "Live rendered data via JavaScript.",
        },
    )

    core = NiraCore(model=MockTestModel())
    core.web_browser_fallback.browser_controller = mock_controller

    page = core.web_browser_fallback.fetch("https://spa-app.example.com")
    assert page.is_success is True
    assert page.is_browser_rendered is True
    assert "Live rendered data" in page.html_content


# --- Scenario 7: Disputed claims vs confirmed facts separation ---
def test_scenario_7_disputed_claims_vs_confirmed_facts():
    verifier = SourceVerifier()

    status_alleged = verifier.assess_claim_status("The defendant was alleged to have stolen confidential code.")
    assert status_alleged == "alleged"

    status_confirmed = verifier.assess_claim_status("NVIDIA officially announced the Blackwell architecture.")
    assert status_confirmed == "verified"

    status_opinion = verifier.assess_claim_status("In my opinion, this was an ill-advised marketing campaign.")
    assert status_opinion == "opinion"


# --- Scenario 8: Natural response without robotic filler ---
def test_scenario_8_no_robotic_filler_in_response():
    core = NiraCore(model=MockTestModel("If you could provide more details or clarify the question, I'd be happy to try to help."))
    mock_engine = MagicMock(spec=WebResearchEngine)
    mock_engine.should_research.return_value = True
    mock_engine.research.return_value = ResearchReport(
        query="what is case happening with the nvidia guy",
        topic="nvidia guy case",
        summary="Jensen Huang has not been accused of any crime; recent reports refer to an employee trade secrets indictment involving Valeo.",
        confidence=0.85,
    )
    core.cognitive_engine.research_engine = mock_engine

    resp = core.chat("what is case happening with the nvidia guy")
    # Must NOT retain the robotic filler
    assert "if you could provide more details" not in resp.lower()
    assert "happy to try to help" not in resp.lower()
    assert "Jensen Huang" in resp or "Valeo" in resp


# --- Scenario 9: Offline / API error graceful degradation ---
def test_scenario_9_offline_graceful_degradation():
    p = MagicMock()
    p.is_available.return_value = True
    p.search.return_value = []

    engine = WebSearchEngine(providers=[p])
    res = engine.search("offline test")
    assert res == []

    research = WebResearchEngine(search_engine=engine)
    report = research.research("offline test")
    assert report.confidence == 0.0
    assert "No search results" in report.summary


# --- Scenario 10: Tool registry visibility ---
def test_scenario_10_all_web_tools_registered():
    core = NiraCore(model=MockTestModel())
    expected_tools = [
        "web.search",
        "web.open_url",
        "web.extract_content",
        "web.research",
        "web.find_information",
        "web.compare_sources",
        "web.get_page_metadata",
        "learning.web_research",
        "learning.query_knowledge",
        "learning.recheck_knowledge",
    ]
    for tool_name in expected_tools:
        assert core.tool_registry.has(tool_name) is True, f"Tool '{tool_name}' missing from registry"


# --- Regression & Live Fix Tests ---
def test_direct_url_planning_and_resolution():
    core = NiraCore(model=MockTestModel())
    prompt = "Open this URL, read the page, and summarise its main claims: https://www.python.org/downloads/"
    
    intent = core.cognitive_engine.understand_intent(prompt)
    assert intent.requires_action is True
    
    from autonomy.goals import Goal
    goal = Goal(title=intent.goal_title, description=prompt)
    plan = core.planner.create_plan(goal)
    
    assert len(plan.steps) == 1
    assert "https://www.python.org/downloads/" in plan.steps[0].description
    
    resolution = core.action_resolver.resolve(plan.steps[0])
    assert resolution.success is True
    assert resolution.action.tool_name == "web.open_url"
    assert resolution.action.arguments["url"] == "https://www.python.org/downloads/"


def test_legacy_step_read_page_does_not_search_page():
    core = NiraCore(model=MockTestModel())
    from autonomy.planning import PlanStep
    
    step1 = PlanStep(description="Read the page")
    res1 = core.action_resolver.resolve(step1)
    assert res1.success is True
    assert res1.action.tool_name == "browser.read_page"
    assert res1.action.arguments.get("query") != "page"

    step2 = PlanStep(description="Summarise main claims")
    res2 = core.action_resolver.resolve(step2)
    assert res2.success is True


def test_research_prompt_planning_does_not_break_into_random_steps():
    core = NiraCore(model=MockTestModel())
    from autonomy.goals import Goal
    
    prompts = [
        "Find three reliable sources explaining how quantum computers work.",
        "What are the latest AI developments from the past 14 days?",
        "What's happening with NVIDIA today? Search recent reports and explain what is confirmed.",
    ]
    for prompt in prompts:
        intent = core.cognitive_engine.understand_intent(prompt)
        assert intent.requires_action is True
        goal = Goal(title=intent.goal_title, description=prompt)
        plan = core.planner.create_plan(goal)
        assert len(plan.steps) == 1
        resolution = core.action_resolver.resolve(plan.steps[0])
        assert resolution.success is True
        assert resolution.action.tool_name == "web.research"


def test_query_distillation():
    from web.search_engine import WebSearchEngine
    q = "What's happening with NVIDIA today? Search recent reports and explain what is confirmed."
    distilled = WebSearchEngine.distill_search_queries(q)
    assert len(distilled) >= 1
    assert any("nvidia" in d.lower() for d in distilled)
    assert not any("search recent reports" in d.lower() for d in distilled)

