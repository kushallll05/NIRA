from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Callable
from uuid import uuid4


@dataclass
class ScheduledTask:
    """Represents a scheduled or recurring task managed by the Priority Scheduler."""

    title: str
    action: dict[str, Any] | Callable[[], Any]
    priority: int = 5  # 1 to 10 scale
    scheduled_time: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    interval_seconds: float | None = None
    repeat: bool = False
    task_id: str = field(default_factory=lambda: str(uuid4()))
    status: str = "scheduled"  # scheduled, running, completed, cancelled
    last_run: datetime | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def is_due(self, now: datetime | None = None) -> bool:
        current_time = now or datetime.now(timezone.utc)
        return self.status == "scheduled" and current_time >= self.scheduled_time

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "priority": self.priority,
            "scheduled_time": self.scheduled_time.isoformat(),
            "interval_seconds": self.interval_seconds,
            "repeat": self.repeat,
            "status": self.status,
            "last_run": self.last_run.isoformat() if self.last_run else None,
            "metadata": self.metadata,
        }


class PriorityScheduler:
    """
    Manages timed, delayed, and recurring proactive tasks for NIRA's autonomous core.
    """

    def __init__(self) -> None:
        self._tasks: dict[str, ScheduledTask] = {}

    def schedule(
        self,
        title: str,
        action: dict[str, Any] | Callable[[], Any],
        run_at: datetime | None = None,
        delay_seconds: float = 0.0,
        interval_seconds: float | None = None,
        priority: int = 5,
        repeat: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> ScheduledTask:
        """Schedule a task for future or recurring execution."""
        if run_at is not None:
            scheduled_time = run_at
        else:
            scheduled_time = datetime.now(timezone.utc) + timedelta(seconds=max(0.0, delay_seconds))

        task = ScheduledTask(
            title=title,
            action=action,
            priority=max(1, min(10, priority)),
            scheduled_time=scheduled_time,
            interval_seconds=interval_seconds,
            repeat=repeat or (interval_seconds is not None and interval_seconds > 0),
            metadata=dict(metadata or {}),
        )

        self._tasks[task.task_id] = task
        return task

    def get_task(self, task_id: str) -> ScheduledTask | None:
        return self._tasks.get(task_id)

    def cancel(self, task_id: str) -> bool:
        """Cancel a scheduled task."""
        task = self._tasks.get(task_id)
        if task is not None and task.status == "scheduled":
            task.status = "cancelled"
            return True
        return False

    def get_due_tasks(self, now: datetime | None = None) -> list[ScheduledTask]:
        """
        Return all tasks due for execution, sorted by priority (highest first)
        and then scheduled_time (earliest first).
        """
        current_time = now or datetime.now(timezone.utc)
        due = [
            task for task in self._tasks.values()
            if task.is_due(current_time)
        ]
        due.sort(key=lambda t: (t.priority, -t.scheduled_time.timestamp()), reverse=True)
        return due

    def mark_executed(
        self,
        task_id: str,
        now: datetime | None = None,
    ) -> None:
        """
        Mark a task as executed. If it is recurring, reschedule it for the next interval;
        otherwise mark completed.
        """
        task = self._tasks.get(task_id)
        if task is None:
            return

        current_time = now or datetime.now(timezone.utc)
        task.last_run = current_time

        if task.repeat and task.interval_seconds and task.interval_seconds > 0:
            task.scheduled_time = current_time + timedelta(seconds=task.interval_seconds)
            task.status = "scheduled"
        else:
            task.status = "completed"

    def list_tasks(self, status: str | None = None) -> list[ScheduledTask]:
        """List tasks, optionally filtered by status."""
        if status:
            return [t for t in self._tasks.values() if t.status == status]
        return list(self._tasks.values())

