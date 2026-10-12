
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4


@dataclass
class Action:
    """
    A structured instruction for Nira to perform an operation.
    """

    tool_name: str
    arguments: dict[str, Any] = field(default_factory=dict)

    action_id: str = field(
        default_factory=lambda: str(uuid4())
    )

    description: str = ""
    status: str = "pending"

    def mark_running(self) -> None:
        """Mark the action as currently executing."""
        self.status = "running"

    def mark_waiting_for_approval(self) -> None:
        """Mark the action as awaiting explicit user approval."""
        self.status = "waiting_for_approval"

    def mark_completed(self) -> None:
        """Mark the action as successfully completed."""
        self.status = "completed"

    def mark_failed(self) -> None:
        """Mark the action as failed."""
        self.status = "failed"
