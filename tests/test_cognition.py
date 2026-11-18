from cognition.engine import CognitiveEngine
from conversation.manager import ConversationManager
from memory.formation import MemoryFormation
from memory.manager import MemoryManager
from memory.store import MemoryStore

class FakeModel:
    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        return "Nira is your AI assistant. I will remember your project."

def create_engine(tmp_path) -> CognitiveEngine:
    database_path = tmp_path / "test_memory.db"

    memory = MemoryManager(
        store=MemoryStore(
            database_path=str(database_path)
        )
    )

    memory_formation = MemoryFormation(
        memory=memory
    )

    model = FakeModel()

    conversation = ConversationManager()

    return CognitiveEngine(
        model=model,
        conversation=conversation,
        memory=memory,
        memory_formation=memory_formation,
    )


def test_cognitive_conversation_pipeline(
    tmp_path,
) -> None:
    engine = create_engine(tmp_path)

    response = engine.respond(
        "My name is Kushal. Reply briefly."
    )

    session = engine.conversation.active_session

    assert response
    assert len(session.messages) == 2

    assert session.messages[0].role == "user"
    assert session.messages[0].content == (
        "My name is Kushal. Reply briefly."
    )

    assert session.messages[1].role == "assistant"
    assert session.messages[1].content == response


def test_cognitive_engine_retrieves_memory(
    tmp_path,
) -> None:
    engine = create_engine(tmp_path)

    engine.memory.remember(
        content="Kushal prefers dark mode.",
        memory_type="preference",
        importance=0.9,
    )

    context = engine._build_context(
        "What mode does Kushal prefer?"
    )

    assert len(context.memories) > 0

    assert context.memories[0].content == (
        "Kushal prefers dark mode."
    )


def test_cognitive_engine_forms_memory(
    tmp_path,
) -> None:
    engine = create_engine(tmp_path)

    response = engine.respond(
        "I am building Nira."
    )

    assert response

    memories = engine.memory.search(
        "Nira"
    )

    assert len(memories) > 0

    assert memories[0].content == (
        "I am building Nira."
    )

    assert memories[0].memory_type == "project"


def test_cognitive_engine_searches_web_when_no_local_info(tmp_path) -> None:
    from learning.web.learner import WebLearner
    from learning.web.verifier import VerifiedFact
    from unittest.mock import MagicMock

    engine = create_engine(tmp_path)
    mock_learner = MagicMock(spec=WebLearner)
    mock_learner.learn.return_value = VerifiedFact(
        topic="case happening of the nvidia guy",
        summary="The DOJ has issued subpoenas to Nvidia and Jensen Huang in an antitrust investigation.",
        confidence=0.85,
        sources=["https://news.example.com/nvidia-probe"],
    )
    engine.web_learner = mock_learner

    # 1. Informational query detection
    assert engine._is_informational_query("what is the case happening of the nvidia guy") is True
    assert engine._is_informational_query("how are you doing today") is False
    assert engine._is_informational_query("what is my password") is False

    # 2. Context building triggers web search when no local knowledge exists
    context = engine._build_context("what is the case happening of the nvidia guy")
    assert len(context.web_knowledge) == 1
    assert "DOJ has issued subpoenas" in context.web_knowledge[0]["summary"]
    mock_learner.learn.assert_called_once()


def test_cognitive_engine_reactive_fallback_on_cutoff_response(tmp_path) -> None:
    from learning.web.learner import WebLearner
    from learning.web.verifier import VerifiedFact
    from unittest.mock import MagicMock

    class OutdatedModel:
        def generate(self, prompt: str, system_prompt: str | None = None) -> str:
            return "As of my last update, details haven't been widely publicized."

    database_path = tmp_path / "test_memory_fallback.db"
    memory = MemoryManager(store=MemoryStore(database_path=str(database_path)))
    engine = CognitiveEngine(
        model=OutdatedModel(),
        conversation=ConversationManager(),
        memory=memory,
        memory_formation=MemoryFormation(memory=memory),
    )

    mock_learner = MagicMock(spec=WebLearner)
    mock_learner.learn.return_value = VerifiedFact(
        topic="the nvidia guy",
        summary="DOJ antitrust probe escalates with subpoenas to Nvidia.",
        confidence=0.9,
        sources=["https://bloomberg.com/nvidia"],
    )
    engine.web_learner = mock_learner

    response = engine.respond("what is the case happening of the nvidia guy")
    assert "DOJ antitrust probe escalates" in response
    assert "https://bloomberg.com/nvidia" in response


def test_scrape_online_intent_and_contextual_resolution(tmp_path) -> None:
    from learning.web.learner import WebLearner
    from learning.web.verifier import VerifiedFact
    from unittest.mock import MagicMock

    engine = create_engine(tmp_path)

    # Prepopulate conversation history
    engine.conversation.add_user_message("what is the case happening of the nvidia guy")
    engine.conversation.add_assistant_message(
        "I found some information about the NVIDIA guy Ka case. It seems to be a criminal case involving the theft of intellectual property. The defendant is alleged to have stolen confidential information from NVIDIA."
    )
    engine.conversation.add_user_message("wow how did she steal?")
    engine.conversation.add_assistant_message(
        "The details of how confidential information was stolen from NVIDIA are under investigation."
    )

    # 1. Informational query detection for scraping / checking online
    assert engine._is_informational_query("can uh chcek online and scrape more information about it") is True
    assert engine._is_informational_query("can you check online for more info") is True

    # 2. Contextual topic resolution resolves "it" to NVIDIA case
    resolved_topic = engine._resolve_contextual_topic("can uh chcek online and scrape more information about it")
    assert "NVIDIA" in resolved_topic
    assert any(k in resolved_topic.lower() for k in ("theft", "case", "stolen"))

    # 3. Intent classification recognizes action request
    intent = engine.understand_intent("can uh chcek online and scrape more information about it")
    assert intent.requires_action is True
    assert intent.action_type == "search"
    assert "NVIDIA" in intent.goal_title

    # 4. Deflection interception: LLM recommending Scrapy / BeautifulSoup is caught by _response_lacks_info
    deflection = (
        "I found some online resources and scraping tools related to the NVIDIA case. "
        "You can try using tools like Scrapy or BeautifulSoup to scrape more information about the case. "
        "However, please note that scraping websites or services without their explicit permission might be against their terms of service."
    )
    assert engine._response_lacks_info(deflection) is True

    # 5. Live web learner replaces deflection with real facts
    mock_learner = MagicMock(spec=WebLearner)
    mock_learner.learn.return_value = VerifiedFact(
        topic="NVIDIA case theft",
        summary="A former Valeo engineer allegedly downloaded 6GB of code and exposed it on screen share.",
        confidence=0.95,
        sources=["https://news.example.com/valeo-nvidia"],
    )
    engine.web_learner = mock_learner

    class DeflectingModel:
        def generate(self, prompt: str, system_prompt: str | None = None) -> str:
            return deflection

    engine.model = DeflectingModel()
    response = engine.respond("can uh chcek online and scrape more information about it")
    assert "former Valeo engineer allegedly downloaded 6GB of code" in response
    assert "https://news.example.com/valeo-nvidia" in response


def test_respond_stream_intercepts_streaming_deflection(tmp_path) -> None:
    from learning.web.learner import WebLearner
    from learning.web.verifier import VerifiedFact
    from unittest.mock import MagicMock

    class StreamingDeflectingModel:
        def generate_stream(self, prompt: str, system_prompt: str | None = None):
            yield "As of my last update, details "
            yield "haven't been widely publicized. "
            yield "You can try using tools like Scrapy to scrape data."

    database_path = tmp_path / "test_stream_deflection.db"
    memory = MemoryManager(store=MemoryStore(database_path=str(database_path)))
    engine = CognitiveEngine(
        model=StreamingDeflectingModel(),
        conversation=ConversationManager(),
        memory=memory,
        memory_formation=MemoryFormation(memory=memory),
    )

    mock_learner = MagicMock(spec=WebLearner)
    mock_learner.learn.return_value = VerifiedFact(
        topic="the nvidia guy",
        summary="Federal prosecutors charged former engineer Mohammad Moniruzzaman with trade secret theft.",
        confidence=0.92,
        sources=["https://reuters.com/tech-nvidia"],
    )
    engine.web_learner = mock_learner

    tokens = []
    response = engine.respond_stream("what is the case happening of the nvidia guy", on_token=tokens.append)
    full_output = "".join(tokens)

    # Verify that the deflection was NOT streamed to the user
    assert "As of my last update" not in full_output
    assert "Scrapy" not in full_output
    # Verify that the real live facts and sources WERE streamed
    assert "charged former engineer Mohammad Moniruzzaman" in full_output
    assert "https://reuters.com/tech-nvidia" in full_output


def test_understand_intent_normalizes_entity_typos(tmp_path) -> None:
    engine = create_engine(tmp_path)
    intent = engine.understand_intent("hi can uh scrape more information about nivida guy")
    assert intent.requires_action is True
    assert intent.action_type == "search"
    assert "nvidia guy" in intent.goal_title.lower()
    assert "nivida" not in intent.goal_title.lower()


def test_multiturn_coreference_and_focus_continuity(tmp_path) -> None:
    from learning.web.learner import WebLearner
    from learning.web.verifier import VerifiedFact
    from unittest.mock import MagicMock

    engine = create_engine(tmp_path)

    # 1. Test clean topic extraction on informal colloquial query
    clean_t1 = engine._extract_clean_search_topic("what is case happening with the nvidia guy")
    assert "nvidia guy" in clean_t1.lower()
    assert "case" in clean_t1.lower()

    # 2. Turn 1: user asks about the nvidia guy
    engine.respond("what is case happening with the nvidia guy")
    session = engine.conversation.active_session
    assert session.current_focus is not None
    assert "nvidia" in session.current_focus.lower()

    # 3. Informational query check on conversational follow-up with pronoun
    follow_up = "no like i want to know why he is in the news so much lately"
    assert engine._is_informational_query(follow_up) is True

    # 4. Contextual topic resolution resolves "he" to the active focus ("the nvidia guy")
    resolved_topic = engine._resolve_contextual_topic(follow_up)
    assert "nvidia" in resolved_topic.lower()
    assert "news" in resolved_topic.lower()


def test_zero_confidence_fallback_never_injected_into_web_knowledge(tmp_path) -> None:
    from learning.web.learner import WebLearner
    from learning.web.verifier import VerifiedFact
    from unittest.mock import MagicMock

    engine = create_engine(tmp_path)
    mock_learner = MagicMock(spec=WebLearner)
    # Simulate failed search returning 0-confidence fallback fact
    mock_learner.learn.return_value = VerifiedFact(
        topic="case happening with the nvidia guy",
        summary="No verified information found for 'case happening with the nvidia guy'.",
        confidence=0.0,
        sources=[],
    )
    engine.web_learner = mock_learner

    context = engine._build_context("what is case happening with the nvidia guy")
    # Verify that the fallback phrase is NOT injected into web_knowledge
    assert len(context.web_knowledge) == 0
    prompt = context.build_prompt()
    assert "No verified information found" not in prompt
    assert "Verified Real-Time Web Knowledge" not in prompt


def test_broken_grammar_and_data_leak_followup(tmp_path) -> None:
    engine = create_engine(tmp_path)

    # 1. Turn 1 with typos and broken grammar: "what ths case which famous about nvidia guy latly"
    t1 = "what ths case which famous about nvidia guy latly"
    clean_t1 = engine._extract_clean_search_topic(t1)
    assert "nvidia guy" in clean_t1
    assert "case" in clean_t1

    assert engine._is_informational_query(t1) is True

    # Process Turn 1
    engine.respond(t1)
    assert engine.conversation.active_session.current_focus is not None
    assert "nvidia" in engine.conversation.active_session.current_focus.lower()

    # 2. Turn 2 clarification: "no it was something like data leak or something"
    t2 = "no it was something like data leak or something"
    assert engine._is_informational_query(t2) is True

    resolved_t2 = engine._resolve_contextual_topic(t2)
    assert "nvidia" in resolved_t2.lower()
    assert "leak" in resolved_t2.lower()

    # 3. Deflection interception for search suggestions
    deflection_legal = (
        "The legal case you're referring to is likely related to NVIDIA's recent dealings... "
        "It might be helpful to search for that term on a reliable news source or a legal database."
    )
    deflection_forum = (
        "Ah, data leaks are a common concern for tech companies... "
        "It might be helpful to search for that term on a reliable news source or a cybersecurity forum."
    )
    assert engine._response_lacks_info(deflection_legal) is True
    assert engine._response_lacks_info(deflection_forum) is True

    # 4. Deflection phrases are stripped from runaway output
    cleaned_resp = engine._clean_runaway_output(deflection_forum)
    assert "cybersecurity forum" not in cleaned_resp




