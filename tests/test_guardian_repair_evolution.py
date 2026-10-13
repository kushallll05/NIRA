from pathlib import Path
import pytest

from guardian.evolution.guard import EvolutionGuard
from guardian.evolution.journal import EvolutionJournal
from guardian.repair.manager import RepairStatus, SelfRepairManager
from guardian.watchdog import NiraGuardian
from core.events.bus import EventBus


def make_fake_runtime():
    class FakeRuntime:
        is_running = False
        tick_count = 0
        uptime = 0.0
        _started_at = None

        def stop(self):
            self.is_running = False

    return FakeRuntime()


class TestSelfRepairManager:
    def test_gather_diagnostics_redacts_secrets(self):
        manager = SelfRepairManager()
        error = ValueError("Authentication failed for api_key=sk-1234567890abcdef")
        diag = manager.gather_diagnostics(error, "auth_module", {"token": "secret_token_val"})
        assert "[REDACTED]" in diag["context"]["token"]
        assert "secret_token_val" not in str(diag)

    def test_propose_and_validate_repair(self):
        manager = SelfRepairManager()
        prop = manager.propose_repair(
            component="test_comp",
            failure_info={"message": "fail"},
            root_cause="bug",
            patch_files={"file.py": "new content"},
        )
        assert prop.status == RepairStatus.PROPOSED

        passed = manager.validate_repair(prop.repair_id, lambda: True)
        assert passed is True
        assert prop.status == RepairStatus.APPROVED

    def test_validation_failure_rejects_proposal(self):
        manager = SelfRepairManager()
        prop = manager.propose_repair(
            component="test_comp",
            failure_info={"message": "fail"},
            root_cause="bug",
            patch_files={"file.py": "bad content"},
        )
        passed = manager.validate_repair(prop.repair_id, lambda: False)
        assert passed is False
        assert prop.status == RepairStatus.REJECTED

    def test_unapproved_deploy_raises(self):
        manager = SelfRepairManager()
        prop = manager.propose_repair(
            component="test_comp",
            failure_info={"message": "fail"},
            root_cause="bug",
            patch_files={"file.py": "content"},
        )
        with pytest.raises(ValueError):
            manager.deploy_repair(prop.repair_id, authorized=False)

    def test_deploy_and_automatic_rollback_on_verification_failure(self, tmp_path):
        target = tmp_path / "module.py"
        target.write_text("original code", encoding="utf-8")

        manager = SelfRepairManager()
        prop = manager.propose_repair(
            component="test_comp",
            failure_info={"message": "bug"},
            root_cause="fix",
            patch_files={str(target): "patched code"},
        )
        manager.validate_repair(prop.repair_id, lambda: True)

        report = manager.deploy_repair(
            prop.repair_id,
            authorized=True,
            verification_runner=lambda: False,
        )
        assert report.status == RepairStatus.ROLLED_BACK
        assert report.rollback_performed is True
        assert target.read_text(encoding="utf-8") == "original code"

    def test_successful_deploy(self, tmp_path):
        target = tmp_path / "module.py"
        target.write_text("original code", encoding="utf-8")

        manager = SelfRepairManager()
        prop = manager.propose_repair(
            component="test_comp",
            failure_info={"message": "bug"},
            root_cause="fix",
            patch_files={str(target): "repaired code"},
        )
        manager.validate_repair(prop.repair_id, lambda: True)

        report = manager.deploy_repair(
            prop.repair_id,
            authorized=True,
            verification_runner=lambda: True,
        )
        assert report.status == RepairStatus.DEPLOYED
        assert not report.rollback_performed
        assert target.read_text(encoding="utf-8") == "repaired code"


class TestEvolutionGuard:
    def test_detects_protected_modules(self):
        guard = EvolutionGuard()
        assert guard.is_protected("security/authorization/authorization.py")
        assert guard.is_protected("guardian/watchdog.py")
        assert guard.is_protected("core/runtime.py")
        assert not guard.is_protected("tools/browser/browser.py")

    def test_untested_evolution_rejected(self):
        guard = EvolutionGuard()
        allowed, reason = guard.evaluate_change(
            files=["tools/new_tool.py"],
            tests_passed=False,
        )
        assert not allowed
        assert "Untested" in reason

    def test_protected_evolution_requires_elevated_approval(self):
        guard = EvolutionGuard()
        allowed, reason = guard.evaluate_change(
            files=["security/authorization/authorization.py"],
            tests_passed=True,
            elevated_approval=False,
        )
        assert not allowed
        assert "elevated authorization" in reason

        allowed2, _ = guard.evaluate_change(
            files=["security/authorization/authorization.py"],
            tests_passed=True,
            elevated_approval=True,
        )
        assert allowed2 is True

    def test_checkpoint_and_rollback(self, tmp_path):
        target = tmp_path / "evolve.py"
        target.write_text("version 1.0", encoding="utf-8")

        guard = EvolutionGuard()
        guard.create_checkpoint("cp-1", [str(target)])

        target.write_text("experimental broken code", encoding="utf-8")
        assert target.read_text(encoding="utf-8") == "experimental broken code"

        success = guard.rollback("cp-1")
        assert success is True
        assert target.read_text(encoding="utf-8") == "version 1.0"

    def test_evolution_journal(self):
        journal = EvolutionJournal()
        entry = journal.record(
            experiment_id="exp-101",
            goal="Add fast cache",
            files_modified=["cache.py"],
            test_results={"speed": "+20%"},
            security_approved=True,
            deployed=True,
        )
        assert entry.experiment_id == "exp-101"
        assert journal.get_entry("exp-101") is not None


class TestNiraGuardianRepairEvolutionIntegration:
    def test_guardian_has_repair_and_evolution(self):
        guardian = NiraGuardian(make_fake_runtime(), EventBus())
        assert isinstance(guardian.repair_manager, SelfRepairManager)
        assert isinstance(guardian.evolution_guard, EvolutionGuard)
