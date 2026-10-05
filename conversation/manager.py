from conversation.session import ConversationSession


class ConversationManager:
    """
    Manages Nira's active conversation session.
    """

    def __init__(self) -> None:
        self._active_session = ConversationSession()

    @property
    def active_session(self) -> ConversationSession:
        """Return the currently active conversation."""
        return self._active_session

    def add_user_message(
        self,
        content: str,
    ) -> None:
        """Add a user message to the active conversation."""
        self._active_session.add_message(
            role="user",
            content=content,
        )

    def add_assistant_message(
        self,
        content: str,
    ) -> None:
        """Add an assistant message to the active conversation."""
        self._active_session.add_message(
            role="assistant",
            content=content,
        )

    def set_topic(self, topic: str | None) -> None:
        """Set the current conversation topic."""
        self._active_session.current_topic = topic

    def set_focus(self, focus: str | None) -> None:
        """Set Nira's current conversation focus."""
        self._active_session.current_focus = focus

    def get_messages(self) -> list:
        """Return messages from the active conversation."""
        return self._active_session.get_messages()