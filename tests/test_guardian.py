"""Tests for the Guardian Watchdog system."""

import time

import pytest

from cognition.model import LanguageModel
from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import RUNTIME_TICK
from guardian.health.monitor import HealthMonitor
from guardian.integrity.checker import IntegrityChecker
from guardian.recovery.restart import RecoveryHandler
from guardian.watchdog import NiraGuardian


class FakeModel(LanguageModel):
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return '{"steps": ["step one", "step two"]}'


def make_nira(tmp_path=None):
    from core.nira import NiraCore
    from memory.store import MemoryStore
    store = MemoryStore(database_path=str(tmp_path / "guardian_test.db")) if tmp_path else None
    return NiraCore(model=FakeModel(), memory_store=store)


def make_fake_runtime():
    class FakeRuntime:
        is_running = False
        tick_count = 0
        uptime = 0.0
        _started_at = None

        def stop(self):
            self.is_running = False

    return FakeRuntime()


# --- HealthMonitor ---

class TestHealthMonitor:
    def test_healthy_before_start(self):
        monitor = HealthMonitor(timeout=2.0, check_interval=0.5)
        assert monitor.is_healthy()

    def test_healthy_after_heartbeat(self):
        monitor = HealthMonitor(timeout=2.0, check_interval=0.5)
        monitor.record_heartbeat()
        assert monitor.is_healthy()

    def test_unhealthy_after_timeout(self):
        monitor = HealthMonitor(timeout=0.1, check_interval=0.05)
        monitor.record_heartbeat()
        time.sleep(0.2)
        assert not monitor.is_healthy()

    def test_on_failure_callback_fires(self):
        fired = []
        monitor = HealthMonitor(timeout=0.1, check_interval=0.05, on_failure=lambda gap: fired.append(gap))
        monitor.start()
        monitor.record_heartbeat()
        time.sleep(0.4)
        monitor.stop()
        assert len(fired) == 1
        assert fired[0] >= 0.1

    def test_on_failure_fires_only_once(self):
        fired = []
        monitor = HealthMonitor(timeout=0.1, check_interval=0.05, on_failure=lambda gap: fired.append(gap))
        monitor.start()
        monitor.record_heartbeat()
        time.sleep(0.5)
        monitor.stop()
        assert len(fired) == 1

    def test_seconds_since_heartbeat_none_before_start(self):
        assert HealthMonitor().seconds_since_heartbeat is None

    def test_seconds_since_heartbeat_after_record(self):
        monitor = HealthMonitor()
        monitor.record_heartbeat()
        time.sleep(0.1)
        assert monitor.seconds_since_heartbeat >= 0.05

    def test_invalid_timeout_raises(self):
        with pytest.raises(ValueError):
            HealthMonitor(timeout=0)

    def test_invalid_check_interval_raises(self):
        with pytest.raises(ValueError):
            HealthMonitor(timeout=1.0, check_interval=-1)


# --- IntegrityChecker ---

class TestIntegrityChecker:
    def test_idle_runtime_is_healthy(self):
        report = IntegrityChecker(make_fake_runtime()).check()
        assert report.healthy

    def test_running_with_ticks_is_healthy(self):
        runtime = make_fake_runtime()
        runtime.is_running = True
        runtime.tick_count = 5
        runtime._started_at = 1.0
        checker = IntegrityChecker(runtime)
        checker.check()
        runtime.tick_count = 6
        assert checker.check().healthy

    def test_running_with_zero_ticks_is_inconsistent(self):
        runtime = make_fake_runtime()
        runtime.is_running = True
        report = IntegrityChecker(runtime).check()
        assert not report.checks["runtime_flag_consistent"]

    def test_stalled_tick_count_flagged(self):
        runtime = make_fake_runtime()
        runtime.is_running = True
        runtime.tick_count = 10
        runtime._started_at = 1.0
        checker = IntegrityChecker(runtime)
        checker.check()
        assert not checker.check().checks["tick_count_advancing"]

    def test_negative_uptime_flagged(self):
        runtime = make_fake_runtime()
        runtime.uptime = -1.0
        assert not IntegrityChecker(runtime).check().checks["uptime_positive"]


# --- RecoveryHandler ---

class TestRecoveryHandler:
    def test_emergency_stop_stops_runtime(self):
        runtime = make_fake_runtime()
        runtime.is_running = True
        handler = RecoveryHandler(runtime)
        handler.emergency_stop("test stop")
        assert not runtime.is_running
        assert handler.emergency_stop_triggered
        assert handler.stop_reason == "test stop"

    def test_emergency_stop_is_idempotent(self):
        runtime = make_fake_runtime()
        runtime.is_running = True
        handler = RecoveryHandler(runtime)
        handler.emergency_stop("first")
        handler.emergency_stop("second")
        assert handler.stop_reason == "first"

    def test_emergency_stop_publishes_event(self):
        runtime = make_fake_runtime()
        events = EventBus()
        received = []
        events.subscribe("guardian.emergency_stop", lambda e: received.append(e))
        RecoveryHandler(runtime, events).emergency_stop("test event")
        events.process_pending()
        assert len(received) == 1
        assert received[0].data["reason"] == "test event"


# --- NiraGuardian ---

class TestNiraGuardian:
    def test_starts_and_stops(self):
        guardian = NiraGuardian(make_fake_runtime(), EventBus())
        guardian.start()
        assert guardian.is_healthy
        guardian.stop()

    def test_heartbeat_via_event(self):
        runtime = make_fake_runtime()
        events = EventBus()
        guardian = NiraGuardian(runtime, events, heartbeat_timeout=5.0)
        guardian.start()
        events.publish(NiraEvent(name=RUNTIME_TICK, data={"tick": 1}))
        events.process_pending()
        assert guardian.is_healthy
        guardian.stop()

    def test_manual_emergency_stop(self):
        runtime = make_fake_runtime()
        runtime.is_running = True
        guardian = NiraGuardian(runtime, EventBus())
        guardian.start()
        guardian.emergency_stop("manual test")
        assert guardian.emergency_stop_triggered
        assert not runtime.is_running
        guardian.stop()

    def test_integrity_check_on_demand(self):
        assert NiraGuardian(make_fake_runtime(), EventBus()).run_integrity_check().healthy


# --- NiraCore API ---

class TestNiraCoreGuardianApi:
    def test_guardian_status_returns_dict(self, tmp_path):
        status = make_nira(tmp_path).guardian_status()
        assert "is_healthy" in status
        assert "emergency_stop_triggered" in status

    def test_emergency_stop_via_nira_core(self, tmp_path):
        nira = make_nira(tmp_path)
        received = []
        nira.events.subscribe("guardian.emergency_stop", lambda e: received.append(e))
        nira.emergency_stop("test from NiraCore")
        nira.events.process_pending()
        assert nira.guardian.emergency_stop_triggered
        assert len(received) == 1

    def test_nira_core_has_guardian(self, tmp_path):
        assert isinstance(make_nira(tmp_path).guardian, NiraGuardian)
