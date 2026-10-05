from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ConversationMessage:
    """
    A single message within a Nira conversation.
    """

    role: str
    content: str

    timestamp: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )

    metadata: dict[str, Any] = field(
        default_factory=dict
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert the message into a serializable dictionary."""
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "metadata": self.metadata,
        }