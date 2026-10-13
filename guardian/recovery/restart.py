"""Handles emergency stop when the Guardian detects a failure."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.events.bus import EventBus
    from core.runtime import NiraRuntime


class RecoveryHandler:
    def __init__(
        self,
        runtime: "NiraRuntime",
        events: "EventBus | None" = None,
    ) -> None:
        self._runtime = runtime
        self._events = events
        self._stopped_at: datetime | None = None
        self._stop_reason: str = ""
        self._emergency_stop_triggered = False

    @property
    def emergency_stop_triggered(self) -> bool:
        return self._emergency_stop_triggered

    @property
    def stop_reason(self) -> str:
        return self._stop_reason

    @property
    def stopped_at(self) -> datetime | None:
        return self._stopped_at

    def emergency_stop(self, reason: str) -> None:
        """Stop the runtime and broadcast why. Idempotent."""
        if self._emergency_stop_triggered:
            return

        self._emergency_stop_triggered = True
        self._stop_reason = reason
        self._stopped_at = datetime.now().astimezone()

        if self._runtime.is_running:
            self._runtime.stop()

        if self._events is not None:
            from core.events.event import NiraEvent
            self._events.publish(
                NiraEvent(
                    name="guardian.emergency_stop",
                    data={
                        "reason": reason,
                        "stopped_at": self._stopped_at.isoformat(),
                    },
                )
            )

        print(f"[Guardian] EMERGENCY STOP — {reason}")
