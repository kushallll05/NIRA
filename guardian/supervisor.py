"""Independent external Guardian Supervisor for Nira process health and recovery."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

from core.paths import is_frozen
from guardian.audit.logger import AuditLogger


def default_supervisor_command() -> list[str]:
    """Return the child launch command for source vs frozen Windows executables."""
    if is_frozen():
        return [sys.executable]
    return [sys.executable, "main.py"]


def write_heartbeat(heartbeat_file: str | Path = "data/guardian_heartbeat.json") -> None:
    """Write a lightweight heartbeat timestamp for an external supervisor."""
    path = Path(heartbeat_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "pid": os.getpid(),
        "timestamp": time.time(),
    }
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(payload), encoding="utf-8")
    temp.replace(path)


@dataclass
class SupervisorConfig:
    command: list[str] = field(default_factory=default_supervisor_command)
    heartbeat_file: Path = Path("data/guardian_heartbeat.json")
    heartbeat_timeout: float = 15.0
    poll_interval: float = 1.0
    max_restarts_in_window: int = 3
    restart_window_seconds: float = 120.0
    safe_mode_flag: str = "--safe-mode"
    auto_restart: bool = True


class GuardianSupervisor:
    """Supervises Nira as an external OS process: detects crashes/freezes and restarts safely."""

    def __init__(
        self,
        config: SupervisorConfig | None = None,
        audit_logger: AuditLogger | None = None,
    ) -> None:
        self.config = config or SupervisorConfig()
        self.audit_logger = audit_logger or AuditLogger()
        self._process: subprocess.Popen[Any] | None = None
        self._restart_timestamps: list[float] = []
        self._in_safe_mode = False
        self._halted = False
        self._stop_requested = False
        self._launch_time: float = 0.0

    @property
    def in_safe_mode(self) -> bool:
        return self._in_safe_mode

    @property
    def halted(self) -> bool:
        return self._halted

    @property
    def is_child_running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def start_child(self, safe_mode: bool = False) -> subprocess.Popen[Any]:
        """Launch the supervised Nira process."""
        cmd = list(self.config.command)
        env = os.environ.copy()
        env["NIRA_HEARTBEAT_FILE"] = str(self.config.heartbeat_file)
        if safe_mode:
            self._in_safe_mode = True
            if self.config.safe_mode_flag not in cmd:
                cmd.append(self.config.safe_mode_flag)
            env["NIRA_SAFE_MODE"] = "1"
        else:
            self._in_safe_mode = False

        self._launch_time = time.monotonic()
        self._process = subprocess.Popen(cmd, env=env)
        self.audit_logger.log(
            event_type="guardian.supervisor_started_child",
            component="GuardianSupervisor",
            data={"pid": self._process.pid, "safe_mode": safe_mode},
        )
        return self._process

    def stop_child(self, timeout: float = 5.0) -> None:
        """Gracefully terminate the supervised child process."""
        self._stop_requested = True
        if self._process is None:
            return
        if self._process.poll() is None:
            self._process.terminate()
            try:
                self._process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=timeout)

    def _is_heartbeat_stale(self) -> bool:
        hb = Path(self.config.heartbeat_file)
        if not hb.is_file():
            # Allow grace period immediately after child launch
            return (time.monotonic() - self._launch_time) > self.config.heartbeat_timeout
        try:
            data = json.loads(hb.read_text(encoding="utf-8"))
            ts = float(data.get("timestamp", 0.0))
            return (time.time() - ts) > self.config.heartbeat_timeout
        except Exception:
            return (time.monotonic() - self._launch_time) > self.config.heartbeat_timeout

    def _prune_restart_window(self, now: float) -> None:
        cutoff = now - self.config.restart_window_seconds
        self._restart_timestamps = [t for t in self._restart_timestamps if t >= cutoff]

    def step(self) -> str:
        """Run one supervision cycle. Returns status string."""
        if self._halted or self._stop_requested:
            return "halted"

        if self._process is None:
            self.start_child(safe_mode=self._in_safe_mode)
            return "started"

        exit_code = self._process.poll()
        if exit_code is None:
            if not self._is_heartbeat_stale():
                return "healthy"
            # Child appears frozen — terminate and recover
            self.audit_logger.log(
                event_type="guardian.supervisor_heartbeat_timeout",
                component="GuardianSupervisor",
                data={"pid": self._process.pid, "timeout": self.config.heartbeat_timeout},
            )
            self._process.terminate()
            try:
                self._process.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait(timeout=2.0)
            failure_reason = "heartbeat_timeout"
        else:
            if exit_code == 0:
                self._halted = True
                return "exited_cleanly"
            failure_reason = f"exit_code_{exit_code}"

        if not self.config.auto_restart:
            self._halted = True
            return f"stopped_{failure_reason}"

        now = time.monotonic()
        self._prune_restart_window(now)
        self._restart_timestamps.append(now)

        if len(self._restart_timestamps) > self.config.max_restarts_in_window:
            if self._in_safe_mode:
                self._halted = True
                self.audit_logger.log(
                    event_type="guardian.supervisor_halted",
                    component="GuardianSupervisor",
                    data={"reason": "Repeated failures even in safe mode"},
                )
                return "halted_crash_loop"

            self.audit_logger.log(
                event_type="guardian.supervisor_safe_mode",
                component="GuardianSupervisor",
                data={"reason": f"Crash loop ({failure_reason}); switching to safe mode"},
            )
            self._restart_timestamps.clear()
            self.start_child(safe_mode=True)
            return "restarted_safe_mode"

        self.audit_logger.log(
            event_type="guardian.supervisor_restart",
            component="GuardianSupervisor",
            data={"reason": failure_reason, "safe_mode": self._in_safe_mode},
        )
        self.start_child(safe_mode=self._in_safe_mode)
        return "restarted"

    def run(self, max_cycles: int | None = None) -> None:
        """Main supervisor loop."""
        cycles = 0
        while not self._stop_requested and not self._halted:
            self.step()
            cycles += 1
            if max_cycles is not None and cycles >= max_cycles:
                break
            time.sleep(self.config.poll_interval)


if __name__ == "__main__":
    supervisor = GuardianSupervisor()
    try:
        supervisor.run()
    except KeyboardInterrupt:
        supervisor.stop_child()

