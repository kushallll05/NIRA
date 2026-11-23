from collections import Counter
from typing import Any

from learning.experience.journal import ExperienceJournal
from learning.experience.models import ExperienceOutcome


class ExperienceReflector:
    """
    Analyzes historical task executions from the ExperienceJournal to extract
    actionable reflection insights for decision-making and planning.
    """

    def __init__(self, journal: ExperienceJournal) -> None:
        self.journal = journal

    def reflect_on_goal(self, goal_title: str) -> dict[str, Any]:
        """
        Retrieves relevant past experiences for a goal title and extracts
        recommendations and hazard warnings.
        """
        similar = self.journal.find_by_title_or_keywords(goal_title, limit=5)
        if not similar:
            return {
                "has_past_experience": False,
                "recommended_tools": [],
                "tools_to_avoid": [],
                "past_failures_detected": False,
                "notes": "No prior experience found for this goal type.",
            }

        successful_tools: list[str] = []
        failed_tools: list[str] = []

        for e in similar:
            if e.outcome == ExperienceOutcome.SUCCESS:
                successful_tools.extend(e.successful_tools)
            elif e.outcome == ExperienceOutcome.FAILURE:
                failed_tools.extend(e.failed_tools)

        recommended = [
            tool for tool, count in Counter(successful_tools).most_common(3)
        ]
        avoid = [
            tool for tool, count in Counter(failed_tools).most_common(2)
            if tool not in recommended
        ]

        past_failures = len(failed_tools) > 0

        notes = f"Found {len(similar)} past execution(s)."
        if past_failures:
            notes += f" Prior failures involved: {', '.join(set(failed_tools))}."
        if recommended:
            notes += f" Prior successes relied on: {', '.join(recommended)}."

        return {
            "has_past_experience": True,
            "recommended_tools": recommended,
            "tools_to_avoid": avoid,
            "past_failures_detected": past_failures,
            "notes": notes,
        }

    def summarize_system_health(self) -> dict[str, Any]:
        """Calculates system-wide tool reliability and recent execution summary."""
        entries = self.journal.list_entries(limit=100)
        if not entries:
            return {
                "total_recorded": 0,
                "overall_success_rate": 1.0,
                "troublesome_tools": [],
            }

        successes = sum(1 for e in entries if e.outcome == ExperienceOutcome.SUCCESS)
        overall_rate = successes / len(entries)

        failure_counts = Counter()
        for e in entries:
            for tool in e.failed_tools:
                failure_counts[tool] += 1

        troublesome = [
            {"tool": tool, "failure_count": count}
            for tool, count in failure_counts.most_common(3)
        ]

        return {
            "total_recorded": len(entries),
            "overall_success_rate": overall_rate,
            "troublesome_tools": troublesome,
        }

