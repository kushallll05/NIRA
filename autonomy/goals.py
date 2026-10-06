from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4


if TYPE_CHECKING:
    from autonomy.planning import Plan


@dataclass
class Goal:
    """
    Represents something Nira may need to accomplish.
    """

    title: str
    description: str = ""
    priority: int = 5

    goal_id: str = field(
        default_factory=lambda: str(uuid4())
    )

    status: str = "pending"

    created_at: datetime = field(
        default_factory=lambda: datetime.now().astimezone()
    )

    deadline: datetime | None = None

    progress: float = 0.0

    active_plan: "Plan | None" = None


class GoalManager:
    """
    Manages Nira's goals and pending work.
    """

    def __init__(self) -> None:
        self._goals: dict[str, Goal] = {}

    def add_goal(
        self,
        title: str,
        description: str = "",
        priority: int = 5,
        deadline: datetime | None = None,
    ) -> Goal:
        """Create and register a new goal."""

        if not 1 <= priority <= 10:
            raise ValueError(
                "Priority must be between 1 and 10."
            )

        goal = Goal(
            title=title,
            description=description,
            priority=priority,
            deadline=deadline,
        )

        self._goals[goal.goal_id] = goal

        return goal

    def get_goal(
        self,
        goal_id: str,
    ) -> Goal | None:
        """Return a goal by ID."""

        return self._goals.get(goal_id)

    def list_goals(self) -> list[Goal]:
        """Return all registered goals."""

        return list(self._goals.values())

    def list_pending_goals(self) -> list[Goal]:
        """Return unfinished goals ordered by priority."""

        pending = [
            goal
            for goal in self._goals.values()
            if goal.status == "pending"
        ]

        pending.sort(
            key=lambda goal: (
                goal.priority,
                goal.created_at,
            ),
            reverse=True,
        )

        return pending

    def get_next_pending_goal(self) -> Goal | None:
        """Return the highest-priority pending goal."""

        pending = self.list_pending_goals()

        if not pending:
            return None

        return pending[0]

    def has_pending_work(self) -> bool:
        """Return whether Nira currently has pending goals."""

        return bool(self.list_pending_goals())

    def update_progress(
        self,
        goal_id: str,
        progress: float,
    ) -> None:
        """Update goal progress."""

        if not 0.0 <= progress <= 1.0:
            raise ValueError(
                "Progress must be between 0.0 and 1.0."
            )

        goal = self._require_goal(goal_id)

        goal.progress = progress

        if progress >= 1.0:
            goal.status = "completed"

    def complete_goal(
        self,
        goal_id: str,
    ) -> None:
        """Mark a goal as completed."""

        goal = self._require_goal(goal_id)

        goal.progress = 1.0
        goal.status = "completed"

    def cancel_goal(
        self,
        goal_id: str,
    ) -> None:
        """Cancel a goal."""

        goal = self._require_goal(goal_id)

        goal.status = "cancelled"

    def _require_goal(
        self,
        goal_id: str,
    ) -> Goal:
        goal = self.get_goal(goal_id)

        if goal is None:
            raise KeyError(
                f"Goal not found: {goal_id}"
            )

        return goal