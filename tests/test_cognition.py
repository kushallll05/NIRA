from cognition.context import Context
from cognition.engine import CognitiveEngine
from cognition.ollama import OllamaModel


def test_cognitive_engine_with_ollama() -> None:
    model = OllamaModel(
        model_name="llama3.2",
    )

    engine = CognitiveEngine(model)

    context = Context()
    context.current_focus = "Testing Nira's Cognitive Core"

    response = engine.respond(
        user_input="Reply with exactly: Cognitive Core online.",
        context=context,
    )

    assert response
    assert isinstance(response, str)
    assert len(response.strip()) > 0