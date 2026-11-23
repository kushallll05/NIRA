from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4


@dataclass
class ActionRecord:
    """Represents a single raw action captured during user demonstration."""

    action_type: str  # e.g., "launch_app", "click", "type", "navigate", "hotkey", "file_read"
    target: str = ""  # e.g., app name, URL, UI element, file path
    value: Any = None  # e.g., text typed, coordinates, hotkey combo
    metadata: dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    action_id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action_id": self.action_id,
            "action_type": self.action_type,
            "target": self.target,
            "value": self.value,
            "metadata": self.metadata,
            "timestamp": self.timestamp.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ActionRecord":
        return cls(
            action_id=data.get("action_id", str(uuid4())),
            action_type=data.get("action_type", ""),
            target=data.get("target", ""),
            value=data.get("value"),
            metadata=data.get("metadata", {}),
            timestamp=(
                datetime.fromisoformat(data["timestamp"])
                if "timestamp" in data
                else datetime.now(timezone.utc)
            ),
        )


@dataclass
class WorkflowStep:
    """A parameterized, executable step within an extracted Workflow."""

    step_index: int
    description: str
    tool_name: str
    tool_arguments: dict[str, Any] = field(default_factory=dict)
    condition: str | None = None
    step_id: str = field(default_factory=lambda: str(uuid4()))

    def to_dict(self) -> dict[str, Any]:
        return {
            "step_id": self.step_id,
            "step_index": self.step_index,
            "description": self.description,
            "tool_name": self.tool_name,
            "tool_arguments": self.tool_arguments,
            "condition": self.condition,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "WorkflowStep":
        return cls(
            step_id=data.get("step_id", str(uuid4())),
            step_index=data.get("step_index", 0),
            description=data.get("description", ""),
            tool_name=data.get("tool_name", ""),
            tool_arguments=data.get("tool_arguments", {}),
            condition=data.get("condition"),
        )


@dataclass
class Workflow:
    """A reusable learned procedure composed of extracted, parameterized steps."""

    title: str
    description: str = ""
    trigger_phrases: list[str] = field(default_factory=list)
    parameters: list[dict[str, Any]] = field(default_factory=list)
    steps: list[WorkflowStep] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)
    workflow_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    run_count: int = 0
    success_count: int = 0
    last_run: datetime | None = None

    @property
    def success_rate(self) -> float:
        if self.run_count == 0:
            return 1.0
        return self.success_count / self.run_count

    def to_dict(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id,
            "title": self.title,
            "description": self.description,
            "trigger_phrases": self.trigger_phrases,
            "parameters": self.parameters,
            "steps": [s.to_dict() for s in self.steps],
            "tags": self.tags,
            "created_at": self.created_at.isoformat(),
            "run_count": self.run_count,
            "success_count": self.success_count,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "success_rate": self.success_rate,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Workflow":
        steps = [WorkflowStep.from_dict(s) for s in data.get("steps", [])]
        return cls(
            workflow_id=data.get("workflow_id", str(uuid4())),
            title=data.get("title", ""),
            description=data.get("description", ""),
            trigger_phrases=data.get("trigger_phrases", []),
            parameters=data.get("parameters", []),
            steps=steps,
            tags=data.get("tags", []),
            created_at=(
                datetime.fromisoformat(data["created_at"])
                if "created_at" in data
                else datetime.now(timezone.utc)
            ),
            run_count=data.get("run_count", 0),
            success_count=data.get("success_count", 0),
            last_run=(
                datetime.fromisoformat(data["last_run"])
                if data.get("last_run")
                else None
            ),
        )

