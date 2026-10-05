from cognition.engine import CognitiveEngine
from cognition.ollama import OllamaModel
from conversation.manager import ConversationManager


def test_cognitive_conversation_pipeline() -> None:
    model = OllamaModel(
        model_name="llama3.2",
    )

    conversation = ConversationManager()

    engine = CognitiveEngine(
        model=model,
        conversation=conversation,
    )

    response = engine.respond(
        "My name is Kushal. Reply briefly."
    )

    session = conversation.active_session

    assert response
    assert len(session.messages) == 2

    assert session.messages[0].role == "user"
    assert session.messages[0].content == (
        "My name is Kushal. Reply briefly."
    )

    assert session.messages[1].role == "assistant"
    assert session.messages[1].content == response