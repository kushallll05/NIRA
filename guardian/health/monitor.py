"""Watches for regular heartbeats from NiraRuntime."""

from __future__ import annotations

from threading import Event, Thread
from time import monotonic
from typing import Callable


class HealthMonitor:
    def __init__(
        self,
        timeout: float = 10.0,
        check_interval: float = 2.0,
        on_failure: Callable[[float], None] | None = None,
    ) -> None:
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero.")
        if check_interval <= 0:
            raise ValueError("check_interval must be greater than zero.")

        self.timeout = timeout
        self.check_interval = check_interval
        self._on_failure = on_failure
        self._last_heartbeat: float | None = None
        self._failure_fired = False
        self._stop_event = Event()
        self._thread: Thread | None = None

    def record_heartbeat(self) -> None:
        """Mark the runtime as alive right now."""
        self._last_heartbeat = monotonic()
        self._failure_fired = False

    def is_healthy(self) -> bool:
        if self._last_heartbeat is None:
            return True
        return (monotonic() - self._last_heartbeat) < self.timeout

    @property
    def last_heartbeat(self) -> float | None:
        return self._last_heartbeat

    @property
    def seconds_since_heartbeat(self) -> float | None:
        if self._last_heartbeat is None:
            return None
        return monotonic() - self._last_heartbeat

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._failure_fired = False
        self._thread = Thread(
            target=self._monitor_loop,
            name="NiraHealthMonitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=self.check_interval + 1.0)
            self._thread = None

    def _monitor_loop(self) -> None:
        while not self._stop_event.wait(self.check_interval):
            self._check_health()

    def _check_health(self) -> None:
        if self._last_heartbeat is None:
            return
        gap = monotonic() - self._last_heartbeat
        if gap >= self.timeout and not self._failure_fired:
            self._failure_fired = True
            if self._on_failure is not None:
                self._on_failure(gap)
