from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class JournalEntry:
    experiment_id: str
    goal: str
    files_modified: list[str]
    test_results: dict[str, Any]
    security_approved: bool
    deployed: bool
    rolled_back: bool = False
    lessons_learned: str = ""
    timestamp: float = field(default_factory=time.time)


class EvolutionJournal:
    def __init__(self) -> None:
        self._entries: list[JournalEntry] = []

    def record(
        self,
        experiment_id: str,
        goal: str,
        files_modified: list[str],
        test_results: dict[str, Any],
        security_approved: bool,
        deployed: bool,
        rolled_back: bool = False,
        lessons_learned: str = "",
    ) -> JournalEntry:
        entry = JournalEntry(
            experiment_id=experiment_id,
            goal=goal,
            files_modified=list(files_modified),
            test_results=dict(test_results),
            security_approved=security_approved,
            deployed=deployed,
            rolled_back=rolled_back,
            lessons_learned=lessons_learned,
        )
        self._entries.append(entry)
        return entry

    def get_entries(self) -> list[JournalEntry]:
        return list(self._entries)

    def get_entry(self, experiment_id: str) -> JournalEntry | None:
        for e in self._entries:
            if e.experiment_id == experiment_id:
                return e
        return None
