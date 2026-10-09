
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ObservationSnapshot:
    timestamp: datetime
    cycle_count: int
    pending_goal_count: int
    active_goal: dict[str, Any] | None = None
    environment: dict[str, Any] = field(default_factory=dict)
    recent_events: list[dict[str, Any]] = field(default_factory=list)
    previous_action: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "timestamp": self.timestamp.isoformat(),
            "cycle_count": self.cycle_count,
            "pending_goal_count": self.pending_goal_count,
            "active_goal": self.active_goal,
            "environment": self.environment,
            "recent_events": self.recent_events,
            "previous_action": self.previous_action,
        }


class ObservationEngine:
    """Collects and structures information available to Nira."""

    
    def observe(
        self,
        *,
        cycle_count: int,
        goals,
        environment: dict[str, Any] | None = None,
        recent_events: list[dict[str, Any]] | None = None,
        previous_action: dict[str, Any] | None = None,
    ) -> ObservationSnapshot:
        active_goal = goals.get_next_pending_goal()

        goal_data = None
        if active_goal is not None:
            goal_data = {
                "goal_id": active_goal.goal_id,
                "title": active_goal.title,
                "description": active_goal.description,
                "priority": active_goal.priority,
                "status": active_goal.status,
                "progress": active_goal.progress,
            }

        return ObservationSnapshot(
            timestamp=datetime.now().astimezone(),
            cycle_count=cycle_count,
            pending_goal_count=1 if goals.has_pending_work() else 0,
            active_goal=goal_data,
            environment=dict(environment or {}),
            recent_events=list(recent_events or []),
            previous_action=previous_action,
        )

