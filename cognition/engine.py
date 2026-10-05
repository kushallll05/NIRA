from cognition.context import Context
from cognition.intent import Intent
from cognition.model import LanguageModel


class CognitiveEngine:
    """
    Coordinates Nira's cognitive processing.

    The engine assembles context, interacts with the language
    model, and produces responses.
    """

    def __init__(self, model: LanguageModel) -> None:
        self.model = model

    def respond(
        self,
        user_input: str,
        context: Context | None = None,
    ) -> str:
        if context is None:
            context = Context()

        context.add_message(
            role="user",
            content=user_input,
        )

        prompt = context.build_prompt()

        response = self.model.generate(
            prompt=prompt,
            system_prompt=self._system_prompt(),
        )

        context.add_message(
            role="assistant",
            content=response,
        )

        return response

    def understand_intent(
        self,
        user_input: str,
    ) -> Intent:
        """
        Create an initial intent representation.

        Full intent reasoning will be expanded as the
        Cognitive Core and tool system are implemented.
        """
        return Intent(
            name="general_request",
            confidence=0.5,
            requires_action=False,
        )

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are Nira, a persistent personal desktop AI agent. "
            "Respond clearly and naturally. "
            "Do not claim to have performed an action unless the "
            "system has actually executed and verified that action."
        )