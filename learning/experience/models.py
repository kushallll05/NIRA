from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any
from uuid import uuid4


class ExperienceOutcome(str, Enum):
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILURE = "failure"


@dataclass
class ExperienceEntry:
    """Records an executed plan outcome and reflection for future learning."""

    goal_id: str
    title: str
    outcome: ExperienceOutcome
    duration_seconds: float = 0.0
    plan_steps: list[dict[str, Any]] = field(default_factory=list)
    successful_tools: list[str] = field(default_factory=list)
    failed_tools: list[str] = field(default_factory=list)
    failed_step_description: str | None = None
    error_message: str | None = None
    reflection_notes: str = ""
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    entry_id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "goal_id": self.goal_id,
            "title": self.title,
            "outcome": self.outcome.value,
            "duration_seconds": self.duration_seconds,
            "plan_steps": self.plan_steps,
            "successful_tools": self.successful_tools,
            "failed_tools": self.failed_tools,
            "failed_step_description": self.failed_step_description,
            "error_message": self.error_message,
            "reflection_notes": self.reflection_notes,
            "timestamp": self.timestamp.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ExperienceEntry":
        return cls(
            entry_id=data.get("entry_id", str(uuid4())),
            goal_id=data.get("goal_id", ""),
            title=data.get("title", ""),
            outcome=ExperienceOutcome(data.get("outcome", "failure")),
            duration_seconds=data.get("duration_seconds", 0.0),
            plan_steps=data.get("plan_steps", []),
            successful_tools=data.get("successful_tools", []),
            failed_tools=data.get("failed_tools", []),
            failed_step_description=data.get("failed_step_description"),
            error_message=data.get("error_message"),
            reflection_notes=data.get("reflection_notes", ""),
            timestamp=(
                datetime.fromisoformat(data["timestamp"])
                if "timestamp" in data
                else datetime.now(timezone.utc)
            ),
        )

