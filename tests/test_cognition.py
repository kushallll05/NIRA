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