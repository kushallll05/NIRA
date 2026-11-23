import pytest
from unittest.mock import MagicMock

from autonomy.controller import AutonomyController, AutonomyLevel
from autonomy.goals import GoalManager
from autonomy.initiative.engine import InitiativeEngine
from autonomy.initiative.opportunity import Opportunity, OpportunityType
from cognition.engine import CognitiveEngine
from memory.formation import MemoryFormation
from memory.manager import MemoryManager
from memory.store import MemoryStore
from conversation.manager import ConversationManager
from web.browser_fallback import BrowserFallbackFetcher
from web.models import FetchedPage


# --- 1. Fuzzy Keywords & Alias Password Lookup Tests ---

class DummyModel:
    def generate(self, prompt, system_prompt=None):
        return "Model response"


@pytest.fixture
def cognitive_engine(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "mem.db"))
    memory = MemoryManager(store=store)
    conversation = ConversationManager()
    model = DummyModel()
    formation = MemoryFormation(memory=memory)
    return CognitiveEngine(
        model=model,
        conversation=conversation,
        memory=memory,
        memory_formation=formation,
    )


def test_built_in_alias_password_lookup(cognitive_engine):
    # Save with "insta"
    resp_save = cognitive_engine.respond("my insta password is secret123")
    assert "saved" in resp_save.lower() or "updated" in resp_save.lower()

    # Query with "instagram"
    resp_query = cognitive_engine.respond("whats my instagram password")
    assert "secret123" in resp_query
    assert "Your instagram password is: secret123" in resp_query


def test_query_with_trailing_conversational_words(cognitive_engine):
    # Save with "insta"
    cognitive_engine.respond("my insta password is 12345")

    # Queries with trailing words: "now?", "today?", "please"
    resp1 = cognitive_engine.respond("whats my instagram password now?")
    assert "12345" in resp1

    resp2 = cognitive_engine.respond("what is my instagram password today?")
    assert "12345" in resp2

    resp3 = cognitive_engine.respond("whats my insta password please")
    assert "12345" in resp3


def test_dynamic_alias_learning(cognitive_engine):
    # Save a password for "portal"
    cognitive_engine.respond("my portal password is portpass")

    # Define dynamic alias: "portal and intranet are same"
    resp_alias = cognitive_engine.respond("portal and intranet is same")
    assert "Understood" in resp_alias
    assert "linked 'portal' and 'intranet'" in resp_alias

    # Now query for "intranet password"
    resp_query = cognitive_engine.respond("whats my intranet password")
    assert "portpass" in resp_query

    # Test "no X and Y are same"
    resp_alias2 = cognitive_engine.respond("no service and portal are the same")
    assert "linked 'service' and 'portal'" in resp_alias2

    resp_query2 = cognitive_engine.respond("whats my service password")
    assert "portpass" in resp_query2


# --- 2. Idle Assistance Never Spawns Autonomous Goals Tests ---

def test_idle_assistance_never_spawns_autonomous_goals():
    controller = AutonomyController(AutonomyLevel.AUTONOMOUS)
    engine = InitiativeEngine(controller=controller)
    gm = GoalManager()

    # Inject an IDLE_ASSISTANCE opportunity
    idle_op = Opportunity(
        title="Nira idle check and assistance offer",
        opportunity_type=OpportunityType.IDLE_ASSISTANCE,
        risk_level="safe",
    )
    engine.detector._custom_detectors.append(lambda ctx: [idle_op])

    result = engine.evaluate_initiative({}, goal_manager=gm)

    # It MUST create a suggestion, but NEVER spawn a Goal in GoalManager!
    assert result.suggestions_created >= 1
    assert result.goals_spawned == 0
    assert not gm.has_pending_work()
    assert len(gm.list_goals()) == 0


# --- 3. Browser Fallback Thread Safety Tests ---

def test_browser_fallback_uses_thread_safe_get_html():
    mock_browser = MagicMock()
    mock_browser.open.return_value = MagicMock(success=True)
    mock_browser.get_html_content.return_value = "<html><body>Rendered</body></html>"

    fallback = BrowserFallbackFetcher(browser_controller=mock_browser)
    page = fallback.fetch("https://example.com")

    assert page.status_code == 200
    assert "Rendered" in page.html_content
    mock_browser.get_html_content.assert_called_once()


# --- 4. Query Typo Normalizer Tests ---

def test_query_typo_normalizer():
    # Test normalization of typos from screenshots
    t1 = CognitiveEngine._normalize_query_typos("whats the recent updstes pf nvidia")
    assert "updates of nvidia" in t1

    t2 = CognitiveEngine._normalize_query_typos("what is the price of tomato in karantaka today")
    assert "karnataka" in t2

    t3 = CognitiveEngine._normalize_query_typos("whats my instgram passwrd")
    assert "instagram password" in t3


# --- 5. Tavily Credit Direct Answer Tests ---

def test_tavily_credit_direct_query(cognitive_engine, monkeypatch, tmp_path):
    from web.tavily_tracker import TavilyCreditTracker
    test_json = tmp_path / "tavily.json"
    tracker = TavilyCreditTracker(storage_path=test_json, default_limit=1000)
    tracker.consume_credits(12)

    # Patch TavilyCreditTracker inside cognition.engine
    monkeypatch.setattr("web.tavily_tracker.TavilyCreditTracker", lambda: tracker)

    resp = cognitive_engine.respond("how many tavily credit is left with me?")
    assert "988" in resp
    assert "12 used" in resp
    assert "1000 monthly limit" in resp

