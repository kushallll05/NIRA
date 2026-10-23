
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import uuid4


@dataclass
class Memory:
    """A persistent piece of information Nira has decided to remember."""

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
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.content = self.content.strip()

        if not self.content:
            raise ValueError("Memory content cannot be empty.")

        if not isinstance(self.memory_type, str) or not self.memory_type.strip():
            raise ValueError("Memory type cannot be empty.")

        if not 0.0 <= float(self.importance) <= 1.0:
            raise ValueError("Memory importance must be between 0 and 1.")

        self.importance = float(self.importance)

        if not isinstance(self.metadata, dict):
            raise ValueError("Memory metadata must be a dictionary.")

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

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Memory":
        """Reconstruct a memory from serialized data."""
        created_at = data.get("created_at")
        last_accessed = data.get("last_accessed")

        return cls(
            content=data["content"],
            memory_type=data.get("memory_type", "general"),
            importance=data.get("importance", 0.5),
            memory_id=data.get("memory_id", str(uuid4())),
            created_at=(
                datetime.fromisoformat(created_at)
                if created_at
                else datetime.now().astimezone()
            ),
            last_accessed=(
                datetime.fromisoformat(last_accessed)
                if last_accessed
                else None
            ),
            metadata=data.get("metadata", {}),
        )
