from __future__ import annotations

import time
import traceback
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from guardian.audit.logger import AuditLogger


class RepairStatus(str, Enum):
    PROPOSED = "proposed"
    VALIDATING = "validating"
    APPROVED = "approved"
    DEPLOYED = "deployed"
    ROLLED_BACK = "rolled_back"
    REJECTED = "rejected"


@dataclass
class RepairProposal:
    repair_id: str
    component: str
    failure_info: dict[str, Any]
    root_cause: str
    patch_files: dict[str, str]
    status: RepairStatus = RepairStatus.PROPOSED
    test_results: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)


@dataclass
class RepairReport:
    repair_id: str
    component: str
    original_failure: str
    root_cause: str
    files_changed: list[str]
    tests_passed: bool
    status: RepairStatus
    rollback_performed: bool = False


class SelfRepairManager:
    def __init__(self, audit_logger: AuditLogger | None = None) -> None:
        self.audit_logger = audit_logger or AuditLogger()
        self._proposals: dict[str, RepairProposal] = {}
        self._reports: dict[str, RepairReport] = {}

    def gather_diagnostics(
        self,
        error: Exception | str,
        component: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        exc_type = type(error).__name__ if isinstance(error, Exception) else "ErrorString"
        tb = traceback.format_exc() if isinstance(error, Exception) else ""
        raw = {
            "component": component,
            "exception_type": exc_type,
            "message": str(error),
            "stack_trace": tb,
            "context": context or {},
            "timestamp": time.time(),
        }
        return self.audit_logger.redact(raw)

    def propose_repair(
        self,
        component: str,
        failure_info: dict[str, Any],
        root_cause: str,
        patch_files: dict[str, str],
    ) -> RepairProposal:
        proposal = RepairProposal(
            repair_id=str(uuid4()),
            component=component,
            failure_info=failure_info,
            root_cause=root_cause,
            patch_files=dict(patch_files),
        )
        self._proposals[proposal.repair_id] = proposal
        self.audit_logger.log(
            event_type="repair.proposed",
            component="SelfRepairManager",
            data={"repair_id": proposal.repair_id, "component": component},
        )
        return proposal

    def validate_repair(
        self,
        repair_id: str,
        test_runner: Callable[[], bool],
    ) -> bool:
        proposal = self._proposals.get(repair_id)
        if proposal is None:
            raise KeyError(f"Unknown repair proposal: {repair_id}")

        proposal.status = RepairStatus.VALIDATING
        try:
            passed = bool(test_runner())
        except Exception as err:
            passed = False
            proposal.test_results["error"] = str(err)

        proposal.test_results["passed"] = passed
        if passed:
            proposal.status = RepairStatus.APPROVED
        else:
            proposal.status = RepairStatus.REJECTED

        self.audit_logger.log(
            event_type="repair.validated",
            component="SelfRepairManager",
            data={"repair_id": repair_id, "passed": passed},
        )
        return passed

    def deploy_repair(
        self,
        repair_id: str,
        authorized: bool = False,
        verification_runner: Callable[[], bool] | None = None,
    ) -> RepairReport:
        proposal = self._proposals.get(repair_id)
        if proposal is None:
            raise KeyError(f"Unknown repair proposal: {repair_id}")

        if proposal.status != RepairStatus.APPROVED and not authorized:
            raise ValueError("Cannot deploy repair: must be approved and authorized.")

        backups: dict[Path, str | None] = {}
        for path_str in proposal.patch_files:
            p = Path(path_str)
            backups[p] = p.read_text(encoding="utf-8") if p.exists() else None

        try:
            for path_str, new_content in proposal.patch_files.items():
                p = Path(path_str)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(new_content, encoding="utf-8")

            if verification_runner is not None and not verification_runner():
                raise RuntimeError("Post-deployment verification failed.")

            proposal.status = RepairStatus.DEPLOYED
            report = RepairReport(
                repair_id=repair_id,
                component=proposal.component,
                original_failure=proposal.failure_info.get("message", ""),
                root_cause=proposal.root_cause,
                files_changed=list(proposal.patch_files.keys()),
                tests_passed=True,
                status=RepairStatus.DEPLOYED,
                rollback_performed=False,
            )
        except Exception as err:
            for p, original in backups.items():
                if original is not None:
                    p.write_text(original, encoding="utf-8")
                elif p.exists():
                    p.unlink()
            proposal.status = RepairStatus.ROLLED_BACK
            report = RepairReport(
                repair_id=repair_id,
                component=proposal.component,
                original_failure=proposal.failure_info.get("message", ""),
                root_cause=f"{proposal.root_cause} (Deployment failed: {err})",
                files_changed=list(proposal.patch_files.keys()),
                tests_passed=False,
                status=RepairStatus.ROLLED_BACK,
                rollback_performed=True,
            )

        self._reports[repair_id] = report
        self.audit_logger.log(
            event_type="repair.deployed" if report.status == RepairStatus.DEPLOYED else "repair.rolled_back",
            component="SelfRepairManager",
            data={"repair_id": repair_id, "status": report.status.value},
        )
        return report

    def get_report(self, repair_id: str) -> RepairReport | None:
        return self._reports.get(repair_id)
