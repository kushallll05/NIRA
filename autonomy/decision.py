
from dataclasses import dataclass

from autonomy.observation import ObservationSnapshot


@dataclass
class DecisionResult:
    action_needed: bool
    reason: str
    selected_goal_id: str | None = None
    confidence: float = 1.0


class DecisionEngine:
    """Decides whether Nira should begin goal-directed work."""

    def decide(
        self,
        observation: ObservationSnapshot,
    ) -> DecisionResult:
        if observation.pending_goal_count == 0:
            return DecisionResult(
                action_needed=False,
                reason="No pending goals require action.",
            )

        goal = observation.active_goal

        if goal is None:
            return DecisionResult(
                action_needed=False,
                reason="Pending work exists, but no goal was selected.",
                confidence=0.0,
            )

        if not goal.get("description", "").strip():
            return DecisionResult(
                action_needed=False,
                reason="The selected goal has no usable description.",
                selected_goal_id=goal.get("goal_id"),
                confidence=0.0,
            )

        return DecisionResult(
            action_needed=True,
            reason=f"Pending goal requires work: {goal['title']}",
            selected_goal_id=goal["goal_id"],
        )
