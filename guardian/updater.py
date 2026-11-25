"""Persistent Update & Rollback Manager for Nira Guardian."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
from typing import Callable

from guardian.audit.logger import AuditLogger
from guardian.evolution.guard import EvolutionGuard


@dataclass
class UpdateRecord:
    """Outcome record for a verified, checkpointed update."""

    update_id: str
    description: str
    files: list[str]
    checkpoint_dir: str
    status: str  # "deployed", "rolled_back", "rejected", "failed"
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    tests_passed: bool = False
    health_check_passed: bool = False
    error: str = ""


class UpdateManager:
    """Verifies, checkpoints, tests, deploys, health-checks, and rolls back updates."""

    def __init__(
        self,
        backup_root: str | Path = "data/backups/updates",
        evolution_guard: EvolutionGuard | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.backup_root = Path(backup_root)
        self.evolution_guard = evolution_guard or EvolutionGuard()
        self.audit_logger = audit_logger or AuditLogger()
        self._records: list[UpdateRecord] = []

    @staticmethod
    def _sha256(path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def create_checkpoint(self, update_id: str, files: list[str]) -> Path:
        """Persistently snapshot target files and metadata before modification."""
        cp_dir = self.backup_root / update_id
        files_dir = cp_dir / "files"
        files_dir.mkdir(parents=True, exist_ok=True)

        manifest: list[dict[str, str | bool]] = []
        for idx, file_path in enumerate(files):
            src = Path(file_path)
            existed = src.is_file()
            entry: dict[str, str | bool] = {
                "original_path": str(src),
                "resolved_path": str(src.resolve()),
                "existed": existed,
                "backup_name": f"{idx}_{src.name}",
                "sha256": self._sha256(src) if existed else "",
            }
            if existed:
                shutil.copy2(src, files_dir / str(entry["backup_name"]))
            manifest.append(entry)

        (cp_dir / "manifest.json").write_text(
            json.dumps({"update_id": update_id, "files": manifest}, indent=2),
            encoding="utf-8",
        )
        self.audit_logger.log(
            event_type="guardian.update_checkpoint",
            component="UpdateManager",
            data={"update_id": update_id, "file_count": len(manifest)},
        )
        return cp_dir

    def rollback(self, update_id: str) -> bool:
        """Restore files from a persistent checkpoint, deleting newly added files."""
        cp_dir = self.backup_root / update_id
        manifest_path = cp_dir / "manifest.json"
        if not manifest_path.is_file():
            return False

        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        files_dir = cp_dir / "files"
        for entry in data.get("files", []):
            target = Path(entry["original_path"])
            if entry.get("existed"):
                backup_file = files_dir / entry["backup_name"]
                if backup_file.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(backup_file, target)
            else:
                if target.is_file():
                    target.unlink()

        self.audit_logger.log(
            event_type="guardian.update_rollback",
            component="UpdateManager",
            data={"update_id": update_id},
        )
        return True

    def apply_update(
        self,
        update_id: str,
        changes: dict[str, str],
        test_runner: Callable[[], bool] | None = None,
        health_check: Callable[[], bool] | None = None,
        elevated_approval: bool = False,
        description: str = "",
    ) -> UpdateRecord:
        """Verify, checkpoint, apply, test, health-check, and auto-rollback on failure."""
        target_files = list(changes.keys())

        # 1. Security boundary & protected-file check
        permitted, reason = self.evolution_guard.evaluate_change(
            files=target_files,
            tests_passed=True,
            elevated_approval=elevated_approval,
        )
        if not permitted:
            record = UpdateRecord(
                update_id=update_id,
                description=description,
                files=target_files,
                checkpoint_dir="",
                status="rejected",
                error=reason,
            )
            self._records.append(record)
            self.audit_logger.log(
                event_type="guardian.update_rejected",
                component="UpdateManager",
                data={"update_id": update_id, "reason": reason},
            )
            return record

        # 2. Persistent checkpoint
        cp_dir = self.create_checkpoint(update_id, target_files)

        # 3. Apply changes
        try:
            for file_path, content in changes.items():
                p = Path(file_path)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding="utf-8")
        except Exception as exc:
            self.rollback(update_id)
            record = UpdateRecord(
                update_id=update_id,
                description=description,
                files=target_files,
                checkpoint_dir=str(cp_dir),
                status="rolled_back",
                error=f"Write error: {exc}",
            )
            self._records.append(record)
            return record

        # 4. Run verification tests
        tests_ok = True
        if test_runner is not None:
            try:
                tests_ok = bool(test_runner())
            except Exception as exc:
                tests_ok = False
                test_err = str(exc)
            else:
                test_err = "Verification tests failed."
        else:
            test_err = ""

        if not tests_ok:
            self.rollback(update_id)
            record = UpdateRecord(
                update_id=update_id,
                description=description,
                files=target_files,
                checkpoint_dir=str(cp_dir),
                status="rolled_back",
                tests_passed=False,
                error=test_err,
            )
            self._records.append(record)
            return record

        # 5. Post-deploy health check
        health_ok = True
        if health_check is not None:
            try:
                health_ok = bool(health_check())
            except Exception as exc:
                health_ok = False
                health_err = str(exc)
            else:
                health_err = "Post-update health check failed."
        else:
            health_err = ""

        if not health_ok:
            self.rollback(update_id)
            record = UpdateRecord(
                update_id=update_id,
                description=description,
                files=target_files,
                checkpoint_dir=str(cp_dir),
                status="rolled_back",
                tests_passed=True,
                health_check_passed=False,
                error=health_err,
            )
            self._records.append(record)
            return record

        record = UpdateRecord(
            update_id=update_id,
            description=description,
            files=target_files,
            checkpoint_dir=str(cp_dir),
            status="deployed",
            tests_passed=True,
            health_check_passed=True,
        )
        self._records.append(record)
        self.audit_logger.log(
            event_type="guardian.update_deployed",
            component="UpdateManager",
            data={"update_id": update_id, "file_count": len(target_files)},
        )
        return record

    def list_records(self) -> list[UpdateRecord]:
        return list(self._records)

