from cognition.context import Context
from cognition.intent import Intent
from cognition.model import LanguageModel
from conversation.manager import ConversationManager


class CognitiveEngine:
    """
    Coordinates Nira's cognitive processing.

    The engine receives conversation context, interacts with
    the language model, and produces responses.
    """

    def __init__(
        self,
        model: LanguageModel,
        conversation: ConversationManager,
    ) -> None:
        self.model = model
        self.conversation = conversation

    def respond(self, user_input: str) -> str:
        """Process a user message and generate Nira's response."""

        self.conversation.add_user_message(user_input)

        context = self._build_context()

        response = self.model.generate(
            prompt=context.build_prompt(),
            system_prompt=self._system_prompt(),
        )

        self.conversation.add_assistant_message(response)

        return response

    def _build_context(self) -> Context:
        """Build cognitive context from the active conversation."""

        context = Context()

        session = self.conversation.active_session

        context.current_focus = session.current_focus

        for message in session.get_messages():
            context.messages.append(message)

        return context

    def understand_intent(
        self,
        user_input: str,
    ) -> Intent:
        """Create the initial intent representation."""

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