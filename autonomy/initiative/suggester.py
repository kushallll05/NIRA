from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from autonomy.initiative.opportunity import Opportunity, OpportunityType


@dataclass
class Suggestion:
    """Represents a proactive suggestion presented to the user."""

    suggestion_id: str = field(default_factory=lambda: str(uuid4()))
    opportunity_id: str = ""
    prompt_text: str = ""
    action_payload: dict[str, Any] = field(default_factory=dict)
    risk_level: str = "safe"
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    status: str = "pending"  # pending, accepted, dismissed, expired

    def to_dict(self) -> dict[str, Any]:
        return {
            "suggestion_id": self.suggestion_id,
            "opportunity_id": self.opportunity_id,
            "prompt_text": self.prompt_text,
            "action_payload": self.action_payload,
            "risk_level": self.risk_level,
            "created_at": self.created_at.isoformat(),
            "status": self.status,
        }


class ProactiveSuggester:
    """
    Formulates and manages proactive suggestions for the user when operating
    under Assisted or bounded Autonomous modes.
    """

    def __init__(self, max_pending: int = 5) -> None:
        self.max_pending = max_pending
        self._suggestions: dict[str, Suggestion] = {}

    def format_suggestion(self, opportunity: Opportunity) -> Suggestion:
        """
        Formulate a polite, natural suggestion from an Opportunity.
        Follows NIRA's communication style: clear, grounded, no robotic fluff.
        """
        op_type = opportunity.opportunity_type

        if op_type == OpportunityType.PENDING_GOAL:
            prompt = (
                f"You have a pending task: '{opportunity.title}'. "
                "Would you like me to proceed with executing it?"
            )
        elif op_type == OpportunityType.SCHEDULED_TASK:
            prompt = (
                f"A scheduled task is due: '{opportunity.title}'. "
                "Should I execute this now?"
            )
        elif op_type == OpportunityType.UNFINISHED_THREAD:
            prompt = (
                f"We left an earlier discussion unfinished regarding '{opportunity.title}'. "
                "Would you like to pick it back up?"
            )
        elif op_type == OpportunityType.STALE_KNOWLEDGE:
            prompt = (
                f"The web data for '{opportunity.title}' may be outdated. "
                "Should I refresh the sources?"
            )
        elif op_type == OpportunityType.IDLE_ASSISTANCE:
            prompt = "I'm ready when you need me. Is there anything you'd like me to assist with?"
        else:
            prompt = f"Opportunity identified: '{opportunity.title}'. Would you like me to handle this?"

        suggestion = Suggestion(
            opportunity_id=opportunity.opportunity_id,
            prompt_text=prompt,
            action_payload=dict(opportunity.suggested_action),
            risk_level=opportunity.risk_level,
        )

        self._suggestions[suggestion.suggestion_id] = suggestion
        opportunity.status = "suggested"
        return suggestion

    def get_pending_suggestions(self) -> list[Suggestion]:
        """Return all pending suggestions ordered by creation time."""
        return [
            s for s in self._suggestions.values()
            if s.status == "pending"
        ]

    def accept_suggestion(self, suggestion_id: str) -> Suggestion | None:
        """User accepted the suggestion; mark accepted and return it."""
        suggestion = self._suggestions.get(suggestion_id)
        if suggestion and suggestion.status == "pending":
            suggestion.status = "accepted"
            return suggestion
        return None

    def dismiss_suggestion(self, suggestion_id: str) -> bool:
        """User dismissed the suggestion."""
        suggestion = self._suggestions.get(suggestion_id)
        if suggestion and suggestion.status == "pending":
            suggestion.status = "dismissed"
            return True
        return False

