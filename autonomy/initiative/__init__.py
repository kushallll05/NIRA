"""
NIRA Initiative Engine Package (Phase 10)
Provides opportunity detection, priority scheduling, proactive suggestions,
and initiative boundaries.
"""

from autonomy.controller import AutonomyController, AutonomyLevel
from autonomy.initiative.opportunity import (
    Opportunity,
    OpportunityDetector,
    OpportunityType,
)
from autonomy.initiative.scheduler import PriorityScheduler, ScheduledTask
from autonomy.initiative.suggester import ProactiveSuggester, Suggestion
from autonomy.initiative.engine import InitiativeEngine

__all__ = [
    "AutonomyController",
    "AutonomyLevel",
    "Opportunity",
    "OpportunityDetector",
    "OpportunityType",
    "PriorityScheduler",
    "ScheduledTask",
    "ProactiveSuggester",
    "Suggestion",
    "InitiativeEngine",
]

