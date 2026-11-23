from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Callable
from uuid import uuid4


class OpportunityType(str, Enum):
    """Types of proactive opportunities identified by the Initiative Engine."""

    PENDING_GOAL = "pending_goal"
    UNFINISHED_THREAD = "unfinished_thread"
    SCHEDULED_TASK = "scheduled_task"
    STALE_KNOWLEDGE = "stale_knowledge"
    SYSTEM_HEALTH = "system_health"
    IDLE_ASSISTANCE = "idle_assistance"
    USER_REMINDER = "user_reminder"


@dataclass
class Opportunity:
    """Represents a discovered opportunity for proactive action or suggestion."""

    title: str
    description: str = ""
    opportunity_type: OpportunityType = OpportunityType.PENDING_GOAL
    priority: int = 5  # 1 to 10 scale (10 is highest)
    source: str = "system"
    suggested_action: dict[str, Any] = field(default_factory=dict)
    risk_level: str = "safe"
    opportunity_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = None
    status: str = "detected"  # detected, suggested, scheduled, executed, dismissed, expired

    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) > self.expires_at

    def to_dict(self) -> dict[str, Any]:
        return {
            "opportunity_id": self.opportunity_id,
            "title": self.title,
            "description": self.description,
            "type": self.opportunity_type.value,
            "priority": self.priority,
            "source": self.source,
            "suggested_action": self.suggested_action,
            "risk_level": self.risk_level,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "status": self.status,
        }


class OpportunityDetector:
    """
    Scans internal state, environment, and goal managers to discover actionable opportunities.
    """

    def __init__(self, idle_cycle_threshold: int = 300) -> None:
        self.idle_cycle_threshold = idle_cycle_threshold
        self._custom_detectors: list[Callable[[dict[str, Any]], list[Opportunity]]] = []
        self._history: dict[str, Opportunity] = {}
        self._last_idle_suggestion_time: datetime | None = None

    def register_detector(
        self,
        detector_fn: Callable[[dict[str, Any]], list[Opportunity]],
    ) -> None:
        """Register a domain-specific opportunity detector callable."""
        if detector_fn not in self._custom_detectors:
            self._custom_detectors.append(detector_fn)

    def detect_opportunities(self, context: dict[str, Any] | None = None) -> list[Opportunity]:
        """
        Run built-in and custom detectors across the provided context.
        Context can include: 'goals', 'cycle_count', 'idle_cycles', 'events', 'memory'.
        """
        ctx = context or {}
        discovered: list[Opportunity] = []

        # 1. Built-in: Check for pending goals needing execution
        goal_manager = ctx.get("goals")
        if goal_manager is not None and hasattr(goal_manager, "list_pending_goals"):
            pending_goals = goal_manager.list_pending_goals()
            for goal in pending_goals[:3]:
                # Don't re-detect goals already in active plans
                if getattr(goal, "status", "") == "pending" and not getattr(goal, "active_plan", None):
                    discovered.append(
                        Opportunity(
                            title=f"Execute pending goal: {goal.title}",
                            description=getattr(goal, "description", "") or f"Goal '{goal.title}' is waiting for autonomous execution.",
                            opportunity_type=OpportunityType.PENDING_GOAL,
                            priority=getattr(goal, "priority", 5),
                            source="goal_manager",
                            suggested_action={"action": "execute_goal", "goal_id": goal.goal_id, "title": goal.title},
                            risk_level="controlled",
                            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
                        )
                    )

        # 2. Built-in: Idle detection & proactive suggestions (rate limited to once per 10 minutes)
        idle_cycles = ctx.get("idle_cycles", 0)
        has_pending = bool(ctx.get("has_pending_work", False))
        now_utc = datetime.now(timezone.utc)
        cooldown_passed = (
            self._last_idle_suggestion_time is None
            or (now_utc - self._last_idle_suggestion_time) > timedelta(minutes=10)
        )
        if idle_cycles >= self.idle_cycle_threshold and not has_pending and cooldown_passed:
            self._last_idle_suggestion_time = now_utc
            discovered.append(
                Opportunity(
                    title="Nira idle check and assistance offer",
                    description=f"System has been idle for {idle_cycles} cycles with zero pending tasks.",
                    opportunity_type=OpportunityType.IDLE_ASSISTANCE,
                    priority=1,
                    source="idle_monitor",
                    suggested_action={"action": "proactive_status_check"},
                    risk_level="safe",
                    expires_at=now_utc + timedelta(minutes=30),
                )
            )

        # 3. Run all custom registered detectors
        for detector in self._custom_detectors:
            try:
                custom_ops = detector(ctx)
                if custom_ops:
                    discovered.extend(custom_ops)
            except Exception:
                pass

        # 4. Deduplicate by title & record
        unique_ops: list[Opportunity] = []
        seen_titles = set()
        for op in discovered:
            if op.title not in seen_titles and not op.is_expired():
                seen_titles.add(op.title)
                unique_ops.append(op)
                self._history[op.opportunity_id] = op

        # Sort by priority descending
        unique_ops.sort(key=lambda x: x.priority, reverse=True)
        return unique_ops

