"""Evolution Engine — controlled capability development, sandbox testing, deployment, and rollback."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Callable
from uuid import uuid4

from evolution.models import CapabilitySpec, EvolutionPlan, EvolutionResult
from evolution.sandbox.workspace import SandboxWorkspace
from evolution.testing.runner import SandboxTestRunner
from evolution.versions.registry import VersionEntry, VersionRegistry
from guardian.evolution.guard import EvolutionGuard
from guardian.updater import UpdateManager


class EvolutionEngine:
    """Develops, sandboxes, tests, security-reviews, deploys, and rolls back capabilities."""

    DANGEROUS_CODE_PATTERNS = (
        re.compile(r"\bos\.system\s*\("),
        re.compile(r"\bsubprocess\.(?:run|Popen|call)\s*\([^)]*shell\s*=\s*True"),
        re.compile(r"\beval\s*\("),
        re.compile(r"\bexec\s*\("),
    )

    def __init__(
        self,
        evolution_guard: EvolutionGuard | None = None,
        update_manager: UpdateManager | None = None,
        sandbox: SandboxWorkspace | None = None,
        test_runner: SandboxTestRunner | None = None,
        version_registry: VersionRegistry | None = None,
        model: Any | None = None,
        safe_mode_check: Callable[[], bool] | None = None,
        emergency_stop_check: Callable[[], bool] | None = None,
        project_root: str | Path = ".",
    ) -> None:
        self.evolution_guard = evolution_guard or EvolutionGuard()
        self.update_manager = update_manager or UpdateManager(
            evolution_guard=self.evolution_guard
        )
        self.sandbox = sandbox or SandboxWorkspace()
        self.test_runner = test_runner or SandboxTestRunner()
        self.version_registry = version_registry or VersionRegistry()
        self.model = model
        self.safe_mode_check = safe_mode_check
        self.emergency_stop_check = emergency_stop_check
        self.project_root = Path(project_root)

    def is_blocked(self) -> tuple[bool, str]:
        if self.emergency_stop_check and self.emergency_stop_check():
            return True, "Evolution blocked: emergency stop is active."
        if self.safe_mode_check and self.safe_mode_check():
            return True, "Evolution blocked: safe mode is active."
        return False, ""

    @staticmethod
    def detect_missing_capability(
        request: str,
        available_tools: list[str],
    ) -> str | None:
        """Identify if a request asks for a capability not covered by available tools."""
        lower = request.strip().lower()
        if not lower:
            return None
        tool_set = {t.lower() for t in available_tools}
        # Simple keyword-to-capability gap detection
        capability_hints = {
            "csv": "csv_analyzer",
            "spreadsheet": "spreadsheet_tool",
            "qr code": "qr_generator",
            "markdown": "markdown_formatter",
        }
        for keyword, cap_name in capability_hints.items():
            if keyword in lower and cap_name not in tool_set:
                return cap_name
        return None

    def define_capability(
        self,
        name: str,
        description: str,
        reason: str,
        target_files: list[str] | None = None,
        dependencies: list[str] | None = None,
    ) -> CapabilitySpec:
        return CapabilitySpec(
            capability_id=f"cap-{uuid4().hex[:8]}",
            name=name,
            description=description,
            reason=reason,
            target_files=list(target_files or []),
            dependencies=list(dependencies or []),
        )

    def security_review(
        self,
        plan: EvolutionPlan,
        tests_passed: bool,
        elevated_approval: bool = False,
    ) -> tuple[bool, str]:
        """Run boundary and static code safety checks before deployment."""
        files = list(plan.changes.keys())
        permitted, reason = self.evolution_guard.evaluate_change(
            files=files,
            tests_passed=tests_passed,
            elevated_approval=elevated_approval,
        )
        if not permitted:
            return False, reason

        if not elevated_approval:
            for path, content in plan.changes.items():
                for pat in self.DANGEROUS_CODE_PATTERNS:
                    if pat.search(content):
                        return False, (
                            f"Security review rejected '{path}': unsafe pattern '{pat.pattern}' detected."
                        )

        return True, "Security review passed."

    def evolve(
        self,
        plan: EvolutionPlan,
        custom_test_runner: Callable[[Path], bool] | None = None,
        health_check: Callable[[], bool] | None = None,
        elevated_approval: bool = False,
        cleanup_sandbox: bool = True,
    ) -> EvolutionResult:
        """Execute full Evolution pipeline: guard -> sandbox -> test -> review -> deploy -> health check."""
        blocked, block_reason = self.is_blocked()
        experiment_id = f"exp-{uuid4().hex[:8]}"
        version = self.version_registry.next_version()

        if blocked:
            return EvolutionResult(
                experiment_id=experiment_id,
                version=version,
                status="blocked",
                error=block_reason,
            )

        # 1. Stage in isolated sandbox
        sb_dir = self.sandbox.create(
            experiment_id=experiment_id,
            changes=plan.changes,
            test_files=plan.test_files,
            project_root=self.project_root,
        )

        try:
            # 2. Run sandbox tests
            test_outcome = self.test_runner.run(
                sandbox_dir=sb_dir,
                custom_runner=custom_test_runner,
            )

            if not test_outcome.passed:
                self._record_all(
                    experiment_id=experiment_id,
                    version=version,
                    plan=plan,
                    tests_passed=False,
                    security_approved=False,
                    security_reason="Skipped deployment: sandbox tests failed.",
                    checkpoint_dir="",
                    status="failed_tests",
                    deployed=False,
                    rolled_back=False,
                    lessons=test_outcome.output[:400],
                )
                return EvolutionResult(
                    experiment_id=experiment_id,
                    version=version,
                    status="failed_tests",
                    sandbox_dir=str(sb_dir),
                    tests_passed=False,
                    test_output=test_outcome.output,
                    error="Sandbox tests failed.",
                )

            # 3. Security review
            sec_ok, sec_reason = self.security_review(
                plan=plan,
                tests_passed=True,
                elevated_approval=elevated_approval,
            )
            if not sec_ok:
                self._record_all(
                    experiment_id=experiment_id,
                    version=version,
                    plan=plan,
                    tests_passed=True,
                    security_approved=False,
                    security_reason=sec_reason,
                    checkpoint_dir="",
                    status="rejected",
                    deployed=False,
                    rolled_back=False,
                    lessons=sec_reason,
                )
                return EvolutionResult(
                    experiment_id=experiment_id,
                    version=version,
                    status="rejected",
                    sandbox_dir=str(sb_dir),
                    tests_passed=True,
                    test_output=test_outcome.output,
                    security_approved=False,
                    security_reason=sec_reason,
                    error=sec_reason,
                )

            # 4. Checkpoint, deploy & health-check via UpdateManager
            update_record = self.update_manager.apply_update(
                update_id=experiment_id,
                changes=plan.changes,
                test_runner=None,  # Already verified in sandbox
                health_check=health_check,
                elevated_approval=elevated_approval,
                description=f"{plan.spec.name}: {plan.spec.reason}",
            )

            rolled_back = update_record.status == "rolled_back"
            deployed = update_record.status == "deployed"

            self._record_all(
                experiment_id=experiment_id,
                version=version,
                plan=plan,
                tests_passed=True,
                security_approved=True,
                security_reason=sec_reason,
                checkpoint_dir=update_record.checkpoint_dir,
                status=update_record.status,
                deployed=deployed,
                rolled_back=rolled_back,
                lessons=update_record.error if rolled_back else "Deployed cleanly.",
            )

            return EvolutionResult(
                experiment_id=experiment_id,
                version=version,
                status=update_record.status,
                sandbox_dir=str(sb_dir),
                tests_passed=True,
                test_output=test_outcome.output,
                security_approved=True,
                security_reason=sec_reason,
                rolled_back=rolled_back,
                error=update_record.error,
            )
        finally:
            if cleanup_sandbox:
                self.sandbox.cleanup(experiment_id)

    def rollback_version(self, version_or_experiment_id: str) -> bool:
        """Manually roll back a previously deployed evolution version."""
        entry = self.version_registry.get_version(version_or_experiment_id)
        if entry is None:
            return False
        ok = self.update_manager.rollback(entry.experiment_id)
        if ok:
            self.version_registry.mark_rolled_back(entry.version)
        return ok

    def _record_all(
        self,
        experiment_id: str,
        version: str,
        plan: EvolutionPlan,
        tests_passed: bool,
        security_approved: bool,
        security_reason: str,
        checkpoint_dir: str,
        status: str,
        deployed: bool,
        rolled_back: bool,
        lessons: str,
    ) -> None:
        self.version_registry.record(
            VersionEntry(
                version=version,
                experiment_id=experiment_id,
                capability_name=plan.spec.name,
                reason=plan.spec.reason,
                changed_files=list(plan.changes.keys()),
                tests_passed=tests_passed,
                dependencies=list(plan.spec.dependencies),
                security_review=security_reason,
                checkpoint_dir=checkpoint_dir,
                status=status,
                rolled_back=rolled_back,
            )
        )
        self.evolution_guard.record_outcome(
            experiment_id=experiment_id,
            goal=f"{plan.spec.name}: {plan.spec.reason}",
            files_modified=list(plan.changes.keys()),
            test_results={"passed": tests_passed},
            security_approved=security_approved,
            deployed=deployed,
            rolled_back=rolled_back,
            lessons_learned=lessons,
        )

