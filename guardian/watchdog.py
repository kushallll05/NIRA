"""NiraGuardian — independent watchdog that monitors Nira's health and integrity."""

from __future__ import annotations

from typing import TYPE_CHECKING

from core.events.types import RUNTIME_TICK
from guardian.boundary.trust import TrustBoundary
from guardian.evolution.guard import EvolutionGuard
from guardian.health.monitor import HealthMonitor
from guardian.integrity.checker import IntegrityChecker
from guardian.recovery.coordinator import RecoveryAction, RecoveryCoordinator, RecoveryDecision
from guardian.recovery.restart import RecoveryHandler
from guardian.repair.manager import SelfRepairManager


if TYPE_CHECKING:
    from core.events.bus import EventBus
    from core.runtime import NiraRuntime


class NiraGuardian:
    def __init__(
        self,
        runtime: "NiraRuntime",
        events: "EventBus",
        heartbeat_timeout: float = 10.0,
        check_interval: float = 2.0,
        protected_files: dict[str, str] | None = None,
    ) -> None:
        self._runtime = runtime
        self._events = events

        self._recovery = RecoveryHandler(runtime=runtime, events=events)
        self._coordinator = RecoveryCoordinator()
        self._repair_manager = SelfRepairManager()
        self._evolution_guard = EvolutionGuard()
        self._trust_boundary = TrustBoundary()
        self._monitor = HealthMonitor(
            timeout=heartbeat_timeout,
            check_interval=check_interval,
            on_failure=self._on_health_failure,
        )
        self._checker = IntegrityChecker(runtime=runtime, protected_files=protected_files)
        self._running = False

    @property
    def is_healthy(self) -> bool:
        return self._monitor.is_healthy()

    @property
    def emergency_stop_triggered(self) -> bool:
        return self._recovery.emergency_stop_triggered

    @property
    def stop_reason(self) -> str:
        return self._recovery.stop_reason

    @property
    def coordinator(self) -> RecoveryCoordinator:
        return self._coordinator

    @property
    def checker(self) -> IntegrityChecker:
        return self._checker

    @property
    def repair_manager(self) -> SelfRepairManager:
        return self._repair_manager

    @property
    def evolution_guard(self) -> EvolutionGuard:
        return self._evolution_guard

    @property
    def trust_boundary(self) -> TrustBoundary:
        return self._trust_boundary

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._events.subscribe(RUNTIME_TICK, self._on_runtime_tick)
        self._monitor.start()
        print("[Guardian] Started.")

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._monitor.stop()
        print("[Guardian] Stopped.")

    def emergency_stop(self, reason: str = "Manual emergency stop.") -> None:
        self._recovery.emergency_stop(reason)

    def handle_failure(self, component: str, error: Exception | str) -> RecoveryDecision:
        decision = self._coordinator.evaluate(component, error)
        if decision.action == RecoveryAction.EMERGENCY_STOP:
            self.emergency_stop(f"[{component}] {decision.reason}")
        return decision

    def run_integrity_check(self):
        return self._checker.check()

    def _on_runtime_tick(self, event) -> None:
        self._monitor.record_heartbeat()
        report = self._checker.check()
        if not report.healthy:
            reason = "; ".join(report.issues) or "Integrity check failed."
            self._recovery.emergency_stop(f"Integrity failure: {reason}")

    def _on_health_failure(self, gap: float) -> None:
        self._recovery.emergency_stop(
            f"Heartbeat timeout: no tick for {gap:.1f}s "
            f"(limit {self._monitor.timeout:.1f}s)."
        )

