from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

from autonomy.controller import AutonomyController, AutonomyLevel
from autonomy.initiative.opportunity import (
    Opportunity,
    OpportunityDetector,
    OpportunityType,
)
from autonomy.initiative.scheduler import PriorityScheduler, ScheduledTask
from autonomy.initiative.suggester import ProactiveSuggester, Suggestion
from core.events.bus import EventBus
from core.events.event import NiraEvent


@dataclass
class InitiativeResult:
    """Outcome of an initiative evaluation cycle."""

    opportunities_detected: int = 0
    suggestions_created: int = 0
    tasks_scheduled: int = 0
    goals_spawned: int = 0
    spawned_goal_ids: list[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


class InitiativeEngine:
    """
    Coordinates NIRA's proactive initiative capabilities:
    - Opportunity detection
    - Priority scheduling
    - Proactive suggestions
    - Initiative boundary enforcement (Manual, Assisted, Autonomous, Full Initiative)
    """

    def __init__(
        self,
        controller: AutonomyController | None = None,
        detector: OpportunityDetector | None = None,
        scheduler: PriorityScheduler | None = None,
        suggester: ProactiveSuggester | None = None,
        events: EventBus | None = None,
    ) -> None:
        self.controller = controller or AutonomyController()
        self.detector = detector or OpportunityDetector()
        self.scheduler = scheduler or PriorityScheduler()
        self.suggester = suggester or ProactiveSuggester()
        self.events = events

    @property
    def level(self) -> AutonomyLevel:
        return self.controller.level

    def set_level(self, level: AutonomyLevel | str, authenticated: bool = True) -> bool:
        return self.controller.set_level(level, authenticated=authenticated)

    def schedule_task(
        self,
        title: str,
        action: dict[str, Any] | Callable[[], Any],
        **kwargs: Any,
    ) -> ScheduledTask:
        """Schedule a proactive or recurring task."""
        task = self.scheduler.schedule(title, action, **kwargs)
        if self.events is not None:
            self.events.publish(
                NiraEvent(
                    name="autonomy.task_scheduled",
                    data=task.to_dict(),
                )
            )
        return task

    def get_pending_suggestions(self) -> list[Suggestion]:
        return self.suggester.get_pending_suggestions()

    def accept_suggestion(
        self,
        suggestion_id: str,
        goal_manager: Any = None,
    ) -> Suggestion | None:
        """User accepted a proactive suggestion; optionally creates a goal in GoalManager."""
        suggestion = self.suggester.accept_suggestion(suggestion_id)
        if suggestion and goal_manager is not None and hasattr(goal_manager, "add_goal"):
            action = suggestion.action_payload
            title = action.get("title", suggestion.prompt_text)
            desc = action.get("description", suggestion.prompt_text)
            priority = action.get("priority", 5)
            goal_manager.add_goal(title=title, description=desc, priority=priority)

        if suggestion and self.events is not None:
            self.events.publish(
                NiraEvent(
                    name="autonomy.suggestion_accepted",
                    data=suggestion.to_dict(),
                )
            )
        return suggestion

    def dismiss_suggestion(self, suggestion_id: str) -> bool:
        dismissed = self.suggester.dismiss_suggestion(suggestion_id)
        if dismissed and self.events is not None:
            self.events.publish(
                NiraEvent(
                    name="autonomy.suggestion_dismissed",
                    data={"suggestion_id": suggestion_id},
                )
            )
        return dismissed

    def evaluate_initiative(
        self,
        context: dict[str, Any] | None = None,
        goal_manager: Any = None,
    ) -> InitiativeResult:
        """
        Main initiative evaluation pass called during autonomous cycles.
        Checks due scheduled tasks and detects proactive opportunities.
        """
        ctx = context or {}
        gm = goal_manager or ctx.get("goals")

        result = InitiativeResult()

        # In Manual mode, zero initiative is permitted.
        if not self.controller.can_discover_opportunities():
            return result

        # 1. Process due scheduled tasks
        due_tasks = self.scheduler.get_due_tasks()
        for task in due_tasks:
            result.tasks_scheduled += 1
            if gm is not None and hasattr(gm, "add_goal"):
                action_data = task.action if isinstance(task.action, dict) else {}
                goal = gm.add_goal(
                    title=f"[Scheduled] {task.title}",
                    description=action_data.get("description", task.title),
                    priority=task.priority,
                )
                result.goals_spawned += 1
                result.spawned_goal_ids.append(goal.goal_id)
            self.scheduler.mark_executed(task.task_id)

        # 2. Detect opportunities
        opportunities = self.detector.detect_opportunities(ctx)
        result.opportunities_detected = len(opportunities)

        for op in opportunities:
            # Skip opportunities that were already suggested or handled
            if op.status != "detected":
                continue

            # ASSISTED MODE: Always formulate proactive suggestions for the user
            if self.controller.level == AutonomyLevel.ASSISTED:
                suggestion = self.suggester.format_suggestion(op)
                result.suggestions_created += 1
                if self.events is not None:
                    self.events.publish(
                        NiraEvent(
                            name="autonomy.suggestion_created",
                            data=suggestion.to_dict(),
                        )
                    )

            # AUTONOMOUS / FULL INITIATIVE MODE:
            elif self.controller.level in (AutonomyLevel.AUTONOMOUS, AutonomyLevel.FULL_INITIATIVE):
                # Idle assistance & user reminders are user-facing suggestions, NOT autonomous tool goals
                if op.opportunity_type in (OpportunityType.IDLE_ASSISTANCE, OpportunityType.USER_REMINDER, OpportunityType.UNFINISHED_THREAD):
                    suggestion = self.suggester.format_suggestion(op)
                    result.suggestions_created += 1
                    if self.events is not None:
                        self.events.publish(
                            NiraEvent(
                                name="autonomy.suggestion_created",
                                data=suggestion.to_dict(),
                            )
                        )
                elif self.controller.can_autonomously_execute(op.risk_level):
                    # Only spawn new goals if it's not already pointing to an existing pending goal
                    if op.opportunity_type != OpportunityType.PENDING_GOAL and gm is not None and hasattr(gm, "add_goal"):
                        action = op.suggested_action
                        goal = gm.add_goal(
                            title=op.title,
                            description=op.description or op.title,
                            priority=op.priority,
                        )
                        op.status = "scheduled"
                        result.goals_spawned += 1
                        result.spawned_goal_ids.append(goal.goal_id)
                else:
                    # High-risk / sensitive actions still require user confirmation
                    suggestion = self.suggester.format_suggestion(op)
                    result.suggestions_created += 1
                    if self.events is not None:
                        self.events.publish(
                            NiraEvent(
                                name="autonomy.suggestion_created",
                                data=suggestion.to_dict(),
                            )
                        )

        if (result.opportunities_detected > 0 or result.goals_spawned > 0) and self.events is not None:
            self.events.publish(
                NiraEvent(
                    name="autonomy.initiative_evaluated",
                    data={
                        "opportunities": result.opportunities_detected,
                        "suggestions": result.suggestions_created,
                        "goals_spawned": result.goals_spawned,
                        "level": self.controller.level.value,
                    },
                )
            )

        return result

