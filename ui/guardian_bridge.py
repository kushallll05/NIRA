from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from core.nira import NiraCore


class GuardianUIBridge:
    def __init__(self, core: "NiraCore") -> None:
        self.core = core

    def get_security_dashboard(self) -> dict[str, Any]:
        guardian = self.core.guardian
        report = guardian.run_integrity_check()
        pending = self.get_pending_approvals()
        recent_audits = self.get_audit_records(limit=20)
        vault = getattr(self.core, "vault", None)

        return {
            "health": {
                "is_healthy": guardian.is_healthy,
                "emergency_stop_triggered": guardian.emergency_stop_triggered,
                "stop_reason": guardian.stop_reason,
                "safe_mode": guardian.safe_mode,
                "safe_mode_reason": guardian.safe_mode_reason,
            },
            "perception": (
                self.core.perception_status()
                if hasattr(self.core, "perception_status")
                else {}
            ),
            "integrity": {
                "healthy": report.healthy,
                "checks": report.checks,
                "issues": report.issues,
            },
            "recent_updates": [
                {
                    "update_id": u.update_id,
                    "description": u.description,
                    "status": u.status,
                    "tests_passed": u.tests_passed,
                    "health_check_passed": u.health_check_passed,
                    "timestamp": u.timestamp,
                }
                for u in guardian.updater.list_records()[-10:]
            ],
            "pending_approvals_count": len(pending),
            "pending_approvals": pending,
            "recent_audit_records": recent_audits,
            "policies": self.get_policies(),
            "vault": {
                "initialized": vault.is_initialized if vault else False,
                "locked": vault.is_locked if vault else True,
                "locked_out": vault.authenticator.is_locked_out() if vault else False,
            },
        }

    def trigger_emergency_stop(self, reason: str = "User triggered emergency stop from UI") -> None:
        self.core.emergency_stop(reason)

    def get_pending_approvals(self) -> list[dict[str, Any]]:
        approvals = self.core.get_pending_approvals()
        return [
            {
                "request_id": req.request_id,
                "tool_name": req.tool_name,
                "arguments": req.arguments,
                "reason": req.reason,
                "status": req.status.value,
                "created_at": req.created_at,
                "expires_at": req.expires_at,
            }
            for req in approvals
        ]

    def resolve_approval(self, request_id: str, approved: bool) -> dict[str, Any]:
        if approved:
            result = self.core.approve_action(request_id)
            return {
                "request_id": request_id,
                "status": "approved",
                "execution_success": result.success,
                "execution_error": result.error,
            }
        decided = self.core.reject_action(request_id)
        return {
            "request_id": request_id,
            "status": decided.status.value,
        }

    def revoke_approval(self, request_id: str) -> dict[str, Any]:
        revoked = self.core.tool_executor.approval_manager.revoke(request_id)
        return {
            "request_id": request_id,
            "status": revoked.status.value,
        }

    def run_integrity_check(self) -> dict[str, Any]:
        report = self.core.guardian.run_integrity_check()
        return {
            "healthy": report.healthy,
            "checks": report.checks,
            "issues": report.issues,
        }

    def get_audit_records(
        self,
        event_type: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        return self.core.tool_executor.audit_logger.get_records(
            event_type=event_type,
            limit=limit,
        )

    def get_policies(self) -> dict[str, Any]:
        auth_engine = self.core.tool_executor.authorization
        return {
            "risk_policies": getattr(auth_engine, "risk_policies", {}),
            "tool_policies": getattr(auth_engine, "tool_policies", {}),
        }

    def get_evolution_journal(self) -> list[dict[str, Any]]:
        journal = self.core.guardian.evolution_guard.journal
        return [
            {
                "experiment_id": e.experiment_id,
                "goal": e.goal,
                "files_modified": e.files_modified,
                "test_results": e.test_results,
                "security_approved": e.security_approved,
                "deployed": e.deployed,
                "rolled_back": e.rolled_back,
                "lessons_learned": e.lessons_learned,
                "timestamp": e.timestamp,
            }
            for e in journal.get_entries()
        ]

    def get_recovery_status(self) -> dict[str, Any]:
        coord = self.core.guardian.coordinator
        repair_mgr = self.core.guardian.repair_manager
        proposals = [
            {
                "repair_id": p.repair_id,
                "component": p.component,
                "root_cause": p.root_cause,
                "status": p.status.value,
                "files": list(p.patch_files.keys()),
                "created_at": p.created_at,
            }
            for p in repair_mgr._proposals.values()
        ]
        reports = [
            {
                "repair_id": r.repair_id,
                "component": r.component,
                "root_cause": r.root_cause,
                "status": r.status.value,
                "tests_passed": r.tests_passed,
                "rollback_performed": r.rollback_performed,
            }
            for r in repair_mgr._reports.values()
        ]
        return {
            "max_retries": coord.max_retries,
            "max_reinitializations": coord.max_reinitializations,
            "active_retry_counts": dict(coord._retry_counts),
            "active_reinit_counts": dict(coord._reinit_counts),
            "proposals": proposals,
            "reports": reports,
        }

    def get_telemetry(self) -> dict[str, Any]:
        runtime = getattr(self.core, "runtime", None)
        state = getattr(self.core, "state", None)
        identity = getattr(self.core, "identity", None)
        return {
            "version": getattr(identity, "version", "1.0.0"),
            "uptime": getattr(runtime, "uptime", 0.0) if runtime else 0.0,
            "tick_count": getattr(runtime, "tick_count", 0) if runtime else 0,
            "is_running": getattr(runtime, "is_running", False) if runtime else False,
            "mode": getattr(state, "mode", "idle") if state else "idle",
            "current_task": getattr(state, "current_task", None) if state else None,
            "current_focus": getattr(state, "current_focus", None) if state else None,
            "state_db_ok": self.core.state_store.check_integrity(),
            "memory_db_ok": self.core.memory_store.check_integrity() if hasattr(self.core, "memory_store") else True,
        }

    def trigger_database_backup(self) -> dict[str, Any]:
        state_bak = str(self.core.state_store.backup())
        mem_bak = str(self.core.memory_store.backup()) if hasattr(self.core, "memory_store") else None
        return {
            "success": True,
            "state_backup": state_bak,
            "memory_backup": mem_bak,
        }

    def send_chat(self, message: str) -> dict[str, Any]:
        response = self.core.chat(message)
        state = getattr(self.core, "state", None)
        return {
            "response": response,
            "mode": getattr(state, "mode", "idle") if state else "idle",
            "current_task": getattr(state, "current_task", None) if state else None,
        }

