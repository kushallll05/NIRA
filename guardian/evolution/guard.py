from __future__ import annotations

from pathlib import Path
from typing import Any

from guardian.audit.logger import AuditLogger
from guardian.evolution.journal import EvolutionJournal


class EvolutionGuard:
    PROTECTED_PATTERNS = {
        "security",
        "guardian",
        "core/identity",
        "core/runtime",
        "config/permissions.json",
    }

    def __init__(
        self,
        journal: EvolutionJournal | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.journal = journal or EvolutionJournal()
        self.audit_logger = audit_logger or AuditLogger()
        self._checkpoints: dict[str, dict[str, str]] = {}

    def is_protected(self, file_path: str) -> bool:
        norm = file_path.replace("\\", "/").lower()
        return any(pat in norm for pat in self.PROTECTED_PATTERNS)

    def evaluate_change(
        self,
        files: list[str],
        tests_passed: bool,
        elevated_approval: bool = False,
    ) -> tuple[bool, str]:
        if not tests_passed:
            return False, "Untested evolution changes cannot be deployed."

        protected_targets = [f for f in files if self.is_protected(f)]
        if protected_targets and not elevated_approval:
            return False, (
                f"Modifying protected components {protected_targets} requires explicit elevated authorization."
            )

        return True, "Evolution change permitted."

    def create_checkpoint(self, checkpoint_id: str, files: list[str]) -> dict[str, str]:
        snapshot = {}
        for f in files:
            p = Path(f)
            if p.is_file():
                snapshot[str(p.resolve())] = p.read_text(encoding="utf-8")
        self._checkpoints[checkpoint_id] = snapshot
        self.audit_logger.log(
            event_type="evolution.checkpoint_created",
            component="EvolutionGuard",
            data={"checkpoint_id": checkpoint_id, "file_count": len(snapshot)},
        )
        return snapshot

    def rollback(self, checkpoint_id: str) -> bool:
        snapshot = self._checkpoints.get(checkpoint_id)
        if snapshot is None:
            return False
        for path_str, original_content in snapshot.items():
            Path(path_str).write_text(original_content, encoding="utf-8")
        self.audit_logger.log(
            event_type="evolution.rollback",
            component="EvolutionGuard",
            data={"checkpoint_id": checkpoint_id},
        )
        return True

    def record_outcome(
        self,
        experiment_id: str,
        goal: str,
        files_modified: list[str],
        test_results: dict[str, Any],
        security_approved: bool,
        deployed: bool,
        rolled_back: bool = False,
        lessons_learned: str = "",
    ):
        return self.journal.record(
            experiment_id=experiment_id,
            goal=goal,
            files_modified=files_modified,
            test_results=test_results,
            security_approved=security_approved,
            deployed=deployed,
            rolled_back=rolled_back,
            lessons_learned=lessons_learned,
        )
