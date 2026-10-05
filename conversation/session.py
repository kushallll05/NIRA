from dataclasses import dataclass, field
from datetime import datetime
from uuid import uuid4

from conversation.message import ConversationMessage


@dataclass
class ConversationSession:
    """
    Represents one continuous conversation with Nira.
    """

    session_id: str = field(
        default_factory=lambda: str(uuid4())
    )

    created_at: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )

    last_activity: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )

    current_topic: str | None = None
    current_focus: str | None = None

    messages: list[ConversationMessage] = field(
        default_factory=list
    )

    def add_message(
        self,
        role: str,
        content: str,
        metadata: dict | None = None,
    ) -> ConversationMessage:
        """Add a message and update session activity."""

        message = ConversationMessage(
            role=role,
            content=content,
            metadata=metadata or {},
        )

        self.messages.append(message)
        self.last_activity = message.timestamp

        return message

    def get_messages(self) -> list[ConversationMessage]:
        """Return the messages in this session."""
        return list(self.messages)

    def message_count(self) -> int:
        """Return the number of messages in this session."""
        return len(self.messages)