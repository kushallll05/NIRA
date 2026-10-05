from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4


@dataclass
class Memory:
    """
    A persistent piece of information Nira has decided to remember.
    """

    content: str

    memory_type: str = "general"

    importance: float = 0.5

    memory_id: str = field(
        default_factory=lambda: str(uuid4())
    )

    created_at: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )

    last_accessed: datetime | None = None

    metadata: dict[str, Any] = field(
        default_factory=dict
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert the memory into serializable data."""
        return {
            "memory_id": self.memory_id,
            "content": self.content,
            "memory_type": self.memory_type,
            "importance": self.importance,
            "created_at": self.created_at.isoformat(),
            "last_accessed": (
                self.last_accessed.isoformat()
                if self.last_accessed
                else None
            ),
            "metadata": self.metadata,
        }