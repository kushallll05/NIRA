import json
from pathlib import Path
from typing import Any

from learning.experience.models import ExperienceEntry, ExperienceOutcome


class ExperienceJournal:
    """
    Persistent journal recording task execution experiences, success/failure outcomes,
    and tool reliability for continuous learning.
    """

    def __init__(
        self,
        storage_path: Path | str = "data/experience_journal.json",
        max_entries: int = 500,
    ) -> None:
        self.storage_path = Path(storage_path)
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.max_entries = max_entries
        self._entries: list[ExperienceEntry] = []
        self._load()

    def _load(self) -> None:
        if not self.storage_path.is_file():
            self._entries = []
            return

        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                self._entries = [
                    ExperienceEntry.from_dict(item)
                    for item in data
                    if isinstance(item, dict) and "entry_id" in item
                ]
        except Exception:
            self._entries = []

    def _save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            data = [e.to_dict() for e in self._entries[-self.max_entries:]]
            with open(self.storage_path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
        except Exception:
            pass

    def record_entry(self, entry: ExperienceEntry) -> None:
        """Append an experience record and persist to disk."""
        self._entries.append(entry)
        if len(self._entries) > self.max_entries:
            self._entries = self._entries[-self.max_entries:]
        self._save()

    def get_entry(self, entry_id: str) -> ExperienceEntry | None:
        for e in self._entries:
            if e.entry_id == entry_id:
                return e
        return None

    def list_entries(
        self,
        outcome: ExperienceOutcome | None = None,
        limit: int = 50,
    ) -> list[ExperienceEntry]:
        """Return recent entries, optionally filtered by outcome."""
        entries = self._entries
        if outcome is not None:
            entries = [e for e in entries if e.outcome == outcome]
        return list(reversed(entries[-limit:]))

    def find_by_title_or_keywords(self, query: str, limit: int = 10) -> list[ExperienceEntry]:
        clean = query.strip().lower()
        matches = [
            e for e in self._entries
            if clean in e.title.lower() or any(clean in word for word in e.title.lower().split())
        ]
        return list(reversed(matches[-limit:]))

    def get_tool_reliability(self, tool_name: str) -> dict[str, Any]:
        """Calculates historical success rate and failure count for a specific tool."""
        total = 0
        successes = 0
        failures = 0

        for e in self._entries:
            if tool_name in e.successful_tools:
                total += 1
                successes += 1
            elif tool_name in e.failed_tools:
                total += 1
                failures += 1

        rate = (successes / total) if total > 0 else 1.0
        return {
            "tool_name": tool_name,
            "total_uses": total,
            "successes": successes,
            "failures": failures,
            "success_rate": rate,
        }
