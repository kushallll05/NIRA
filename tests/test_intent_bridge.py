"""
Tests for the intent detection system and the chat → goal bridge.

What we test:
1.  Pure intent classification in CognitiveEngine.understand_intent():
      - Plain conversation returns requires_action=False.
      - Action verbs trigger requires_action=True with correct action_type.
      - Polite prefixes ("can you ...", "Nira, ...") are stripped before matching.
      - goal_title and extracted_target are populated correctly.

2.  End-to-end bridge in NiraCore.chat():
      - A conversational message does NOT create a goal.
      - An action message DOES create a goal in GoalManager.
      - The correct EventBus events fire in the right order.
"""

import pytest

from cognition.engine import CognitiveEngine
from cognition.model import LanguageModel
from conversation.manager import ConversationManager
from memory.formation import MemoryFormation
from memory.manager import MemoryManager
from memory.store import MemoryStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class FakeModel(LanguageModel):
    """Always returns the same canned response so tests are deterministic."""

    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "Understood, I will handle that for you."


def make_engine(tmp_path) -> CognitiveEngine:
    store = MemoryStore(database_path=str(tmp_path / "intent_test.db"))
    memory = MemoryManager(store=store)
    return CognitiveEngine(
        model=FakeModel(),
        conversation=ConversationManager(),
        memory=memory,
        memory_formation=MemoryFormation(memory=memory),
    )


# ---------------------------------------------------------------------------
# Part 1: Intent classification unit tests
# ---------------------------------------------------------------------------

class TestIntentClassification:
    def test_plain_question_is_conversation(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("What is a neural network?")
        assert not intent.requires_action
        assert intent.name == "conversation"
        assert intent.action_type == "chat"

    def test_search_triggers_action(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("search for Python tutorials")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "search"
        assert "Python tutorials" in intent.extracted_target
        assert "Search" in intent.goal_title

    def test_open_google_is_browse(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("open google")
        assert intent.requires_action
        assert intent.action_type == "browse"

    def test_navigate_to_url_is_browse(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent(
            "navigate to https://docs.python.org"
        )
        assert intent.requires_action
        assert intent.action_type == "browse"
        assert "docs.python.org" in intent.extracted_target

    def test_system_keyword_triggers_system_type(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("open the file explorer")
        assert intent.requires_action
        assert intent.action_type == "system"

    def test_polite_prefix_stripped_can_you(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("can you search for dark mode tips")
        assert intent.requires_action
        assert intent.action_type == "search"

    def test_polite_prefix_stripped_nira(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("Nira, open YouTube")
        assert intent.requires_action
        assert intent.action_type == "browse"

    def test_goal_title_is_clean(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("search for Python docs")
        assert intent.goal_title == "Search for Python docs"

    def test_confidence_conversation(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("Hello, how are you?")
        assert intent.confidence == 0.9

    def test_confidence_action(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("search for news")
        assert intent.confidence == 0.85

    def test_leading_punctuation_in_intent_classification(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("- Search for Python tutorials")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "search"
        assert "Python tutorials" in intent.extracted_target
        assert intent.goal_title == "Search for Python tutorials"

    def test_search_on_youtube_is_search_intent(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("Search for Python tutorials on YouTube")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "search"

    def test_open_youtube_for_me_cleans_suffix(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("open youtube for me")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "browse"
        assert intent.goal_title == "Open youtube"
        assert intent.extracted_target == "youtube"

    def test_now_search_triggers_search_action(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("now search animal movie trailer")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "search"
        assert intent.goal_title == "Search animal movie trailer"
        assert intent.extracted_target == "animal movie trailer"

    def test_oprn_typo_triggers_open_action(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("oprn youtube for me")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "browse"
        assert intent.goal_title == "Open youtube"
        assert intent.extracted_target == "youtube"

    def test_in_youtube_search_triggers_search_action(self, tmp_path):
        engine = make_engine(tmp_path)
        intent = engine.understand_intent("in youtube search animal")
        assert intent.requires_action
        assert intent.name == "action_request"
        assert intent.action_type == "search"
        assert intent.goal_title == "Search YouTube for animal"
        assert intent.extracted_target == "animal"

    def test_conversational_fillers_trigger_action(self, tmp_path):
        engine = make_engine(tmp_path)
        for cmd in [
            "sari open whatsapp",
            "sari, open whatsapp",
            "seri open chrome",
            "accha in google search python",
            "bro close google",
            "machan open whatsapp",
        ]:
            intent = engine.understand_intent(cmd)
            assert intent.requires_action, f"Failed for {cmd}"
            assert intent.name == "action_request", f"Failed for {cmd}"

    def test_conversational_questions_stay_chat(self, tmp_path):
        engine = make_engine(tmp_path)
        for cmd in [
            "why open whatsapp",
            "how to open whatsapp",
            "what does open mean",
        ]:
            intent = engine.understand_intent(cmd)
            assert not intent.requires_action, f"Failed for {cmd}"
            assert intent.action_type == "chat", f"Failed for {cmd}"

    def test_latest_developments_and_sources_trigger_action(self, tmp_path):
        engine = make_engine(tmp_path)
        for cmd in [
            "What are the latest AI developments from the past 14 days?",
            "what are the latest developments in quantum computing",
            "tell me about the latest AI news",
            "Find three reliable sources explaining how quantum computers work.",
        ]:
            intent = engine.understand_intent(cmd)
            assert intent.requires_action, f"Failed for {cmd}"
            assert intent.name == "action_request", f"Failed for {cmd}"
            assert intent.action_type == "search", f"Failed for {cmd}"



# ---------------------------------------------------------------------------
# Part 2: NiraCore.chat → Goal bridge integration tests
# ---------------------------------------------------------------------------

class TestChatGoalBridge:
    def _make_nira(self, tmp_path):
        from core.nira import NiraCore
        from memory.store import MemoryStore

        store = MemoryStore(database_path=str(tmp_path / "bridge_test.db"))
        return NiraCore(model=FakeModel(), memory_store=store)

    def test_chat_conversation_does_not_create_goal(self, tmp_path):
        nira = self._make_nira(tmp_path)
        nira.chat("How are you today?")
        assert len(nira.runtime.goals.list_goals()) == 0

    def test_chat_action_creates_goal(self, tmp_path):
        nira = self._make_nira(tmp_path)
        nira.chat("search for Python tutorials")
        goals = nira.runtime.goals.list_goals()
        assert len(goals) == 1
        assert "Python tutorials" in goals[0].title
        assert goals[0].priority == 7

    def test_chat_action_goal_description_is_original_input(self, tmp_path):
        nira = self._make_nira(tmp_path)
        user_input = "search for Python tutorials"
        nira.chat(user_input)
        goal = nira.runtime.goals.list_goals()[0]
        assert goal.description == user_input

    def test_chat_emits_goal_created_event(self, tmp_path):
        nira = self._make_nira(tmp_path)
        goal_events = []
        nira.events.subscribe(
            "autonomy.goal_created_from_chat",
            lambda e: goal_events.append(e),
        )
        nira.chat("find the latest Python release notes")
        nira.events.process_pending()
        assert len(goal_events) == 1
        assert goal_events[0].data["action_type"] == "search"

    def test_chat_still_returns_text_response(self, tmp_path):
        nira = self._make_nira(tmp_path)
        response = nira.chat("open YouTube")
        assert isinstance(response, str)
        assert len(response) > 0

    def test_multiple_action_chats_create_multiple_goals(self, tmp_path):
        nira = self._make_nira(tmp_path)
        nira.chat("search for news")
        nira.chat("open google")
        goals = nira.runtime.goals.list_goals()
        assert len(goals) == 2
