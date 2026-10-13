import json
from pathlib import Path

from core.events.bus import EventBus
from guardian.integrity.checker import IntegrityChecker
from guardian.recovery.coordinator import (
    FailureCategory,
    RecoveryAction,
    RecoveryCoordinator,
)
from guardian.watchdog import NiraGuardian


def make_fake_runtime():
    class FakeRuntime:
        is_running = False
        tick_count = 0
        uptime = 0.0
        _started_at = None

        def stop(self):
            self.is_running = False

    return FakeRuntime()


class TestIntegrityCheckerBaseline:
    def test_unmodified_file_passes(self, tmp_path):
        f = tmp_path / "protected.json"
        f.write_text(json.dumps({"key": "original"}), encoding="utf-8")

        checker = IntegrityChecker(make_fake_runtime())
        checker.register_baseline(f)

        report = checker.check()
        assert report.healthy
        assert report.checks["file_integrity_protected.json"]

    def test_modified_file_fails(self, tmp_path):
        f = tmp_path / "protected.json"
        f.write_text(json.dumps({"key": "original"}), encoding="utf-8")

        checker = IntegrityChecker(make_fake_runtime())
        checker.register_baseline(f)

        f.write_text(json.dumps({"key": "tampered"}), encoding="utf-8")

        report = checker.check()
        assert not report.healthy
        assert not report.checks["file_integrity_protected.json"]
        assert any("checksum mismatch" in issue for issue in report.issues)

    def test_corrupted_json_fails(self, tmp_path):
        f = tmp_path / "protected.json"
        f.write_text("{invalid json", encoding="utf-8")

        checker = IntegrityChecker(make_fake_runtime())
        checker.register_baseline(f, expected_hash="dummy")

        report = checker.check()
        assert not report.healthy
        assert any("corrupted or malformed" in issue for issue in report.issues)

    def test_missing_file_fails(self, tmp_path):
        f = tmp_path / "missing.json"
        f.write_text("{}", encoding="utf-8")
        checker = IntegrityChecker(make_fake_runtime())
        checker.register_baseline(f)
        f.unlink()

        report = checker.check()
        assert not report.healthy
        assert any("missing" in issue for issue in report.issues)


class TestRecoveryCoordinator:
    def test_classify_failures(self):
        coord = RecoveryCoordinator()
        assert coord.classify_failure(TimeoutError("request timeout")) == FailureCategory.TRANSIENT
        assert coord.classify_failure("database disk image is malformed") == FailureCategory.STATE_CORRUPTION
        assert coord.classify_failure("checksum mismatch on policy") == FailureCategory.INTEGRITY_VIOLATION
        assert coord.classify_failure("service disconnected") == FailureCategory.COMPONENT_ERROR

    def test_bounded_retries_and_exhaustion(self):
        coord = RecoveryCoordinator(max_retries=2)
        d1 = coord.evaluate("network", TimeoutError("timeout"))
        assert d1.action == RecoveryAction.RETRY
        assert d1.attempt == 1

        d2 = coord.evaluate("network", TimeoutError("timeout"))
        assert d2.action == RecoveryAction.RETRY
        assert d2.attempt == 2

        d3 = coord.evaluate("network", TimeoutError("timeout"))
        assert d3.action == RecoveryAction.ALTERNATIVE_STRATEGY
        assert d3.attempt == 3

    def test_integrity_failure_triggers_emergency_stop(self):
        coord = RecoveryCoordinator()
        d = coord.evaluate("policy", "checksum mismatch on config")
        assert d.action == RecoveryAction.EMERGENCY_STOP

    def test_reinit_handler_execution(self):
        coord = RecoveryCoordinator()
        reinitialized = []
        coord.register_reinit_handler("browser", lambda: (reinitialized.append(True) or True))

        dec = coord.evaluate("browser", "browser crashed")
        assert dec.action == RecoveryAction.REINITIALIZE
        success = coord.execute_recovery(dec)
        assert success is True
        assert len(reinitialized) == 1


class TestGuardianHealingIntegration:
    def test_guardian_handle_failure(self):
        guardian = NiraGuardian(make_fake_runtime(), EventBus())
        dec = guardian.handle_failure("ollama", TimeoutError("timeout"))
        assert dec.action == RecoveryAction.RETRY
        assert not guardian.emergency_stop_triggered

        dec2 = guardian.handle_failure("auth", "Integrity failure: checksum mismatch")
        assert dec2.action == RecoveryAction.EMERGENCY_STOP
        assert guardian.emergency_stop_triggered
        assert "Integrity violation" in guardian.stop_reason

    def test_tick_detects_file_tampering_and_stops(self, tmp_path):
        cfg = tmp_path / "permissions.json"
        cfg.write_text(json.dumps({"safe": "allow"}), encoding="utf-8")

        runtime = make_fake_runtime()
        runtime.is_running = True
        runtime.tick_count = 1
        runtime._started_at = 1.0

        events = EventBus()
        guardian = NiraGuardian(runtime, events)
        guardian.checker.register_baseline(cfg)

        cfg.write_text(json.dumps({"safe": "tampered"}), encoding="utf-8")

        from core.events.event import NiraEvent
        from core.events.types import RUNTIME_TICK
        guardian.start()
        events.publish(NiraEvent(name=RUNTIME_TICK, data={"tick": 2}))
        events.process_pending()

        assert guardian.emergency_stop_triggered
        assert "Integrity failure" in guardian.stop_reason
        guardian.stop()
