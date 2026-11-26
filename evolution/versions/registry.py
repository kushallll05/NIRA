"""Persistent version registry for Nira Evolution Engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path


@dataclass
class VersionEntry:
    version: str
    experiment_id: str
    capability_name: str
    reason: str
    changed_files: list[str]
    tests_passed: bool
    dependencies: list[str]
    security_review: str
    checkpoint_dir: str
    status: str  # "deployed", "rolled_back", "rejected", "failed_tests"
    rolled_back: bool = False
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class VersionRegistry:
    """Tracks evolution versions, metadata, and rollback pointers on disk."""

    def __init__(self, registry_path: str | Path = "data/evolution_versions.json") -> None:
        self.registry_path = Path(registry_path)
        self._entries: list[VersionEntry] = self._load()

    def _load(self) -> list[VersionEntry]:
        if not self.registry_path.is_file():
            return []
        try:
            raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return [VersionEntry(**item) for item in raw]
        except Exception:
            pass
        return []

    def _save(self) -> None:
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.registry_path.with_suffix(".tmp")
        temp.write_text(
            json.dumps([asdict(e) for e in self._entries], indent=2),
            encoding="utf-8",
        )
        temp.replace(self.registry_path)

    def next_version(self) -> str:
        """Return next semantic evolution version string (e.g. '0.1.0', '0.1.1')."""
        return f"0.1.{len(self._entries) + 1}"

    def record(self, entry: VersionEntry) -> VersionEntry:
        self._entries.append(entry)
        self._save()
        return entry

    def mark_rolled_back(self, version_or_experiment_id: str) -> bool:
        for entry in reversed(self._entries):
            if (
                entry.version == version_or_experiment_id
                or entry.experiment_id == version_or_experiment_id
            ):
                entry.rolled_back = True
                entry.status = "rolled_back"
                self._save()
                return True
        return False

    def list_versions(self) -> list[VersionEntry]:
        return list(self._entries)

    def get_version(self, version_or_experiment_id: str) -> VersionEntry | None:
        for entry in reversed(self._entries):
            if (
                entry.version == version_or_experiment_id
                or entry.experiment_id == version_or_experiment_id
            ):
                return entry
        return None

