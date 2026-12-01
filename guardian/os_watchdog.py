"""OS-level Windows Task Scheduler supervision helpers for Nira Guardian."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
from typing import Any

from core.paths import get_app_dir, is_frozen


@dataclass
class WatchdogTaskResult:
    """Result of querying or managing the OS-level Guardian scheduled task."""

    success: bool
    task_name: str
    command: list[str]
    dry_run: bool = False
    registered: bool | None = None
    output: str = ""
    error: str = ""


class WindowsWatchdogManager:
    """Builds and manages a Windows Task Scheduler watchdog for Nira Guardian."""

    DEFAULT_TASK_NAME = "NIRA_Guardian_Watchdog"

    def __init__(
        self,
        task_name: str = DEFAULT_TASK_NAME,
        app_dir: Path | None = None,
    ) -> None:
        self.task_name = task_name.strip() or self.DEFAULT_TASK_NAME
        self.app_dir = Path(app_dir) if app_dir is not None else get_app_dir()

    def supervisor_command_line(self) -> str:
        """Build the exact executable + argument string launched by Task Scheduler."""
        if is_frozen():
            exe = self.app_dir / "NIRA.exe"
            return f'"{exe}" --guardian'
        return f'"{sys.executable}" -m guardian.supervisor'

    def build_register_command(self) -> list[str]:
        """Return the schtasks /Create command to supervise Guardian at user logon."""
        return [
            "schtasks",
            "/Create",
            "/TN",
            self.task_name,
            "/TR",
            self.supervisor_command_line(),
            "/SC",
            "ONLOGON",
            "/RL",
            "LIMITED",
            "/F",
        ]

    def build_query_command(self) -> list[str]:
        return ["schtasks", "/Query", "/TN", self.task_name, "/FO", "LIST"]

    def build_unregister_command(self) -> list[str]:
        return ["schtasks", "/Delete", "/TN", self.task_name, "/F"]

    def register(self, dry_run: bool = True) -> WatchdogTaskResult:
        """Register (or preview) the Guardian scheduled task in Windows Task Scheduler."""
        cmd = self.build_register_command()
        if dry_run:
            return WatchdogTaskResult(
                success=True,
                task_name=self.task_name,
                command=cmd,
                dry_run=True,
                output="Dry-run preview; Task Scheduler not modified.",
            )
        return self._run_schtasks(cmd)

    def unregister(self, dry_run: bool = True) -> WatchdogTaskResult:
        """Unregister (or preview removal of) the Guardian scheduled task."""
        cmd = self.build_unregister_command()
        if dry_run:
            return WatchdogTaskResult(
                success=True,
                task_name=self.task_name,
                command=cmd,
                dry_run=True,
                output="Dry-run preview; Task Scheduler not modified.",
            )
        return self._run_schtasks(cmd)

    def status(self) -> WatchdogTaskResult:
        """Query Windows Task Scheduler for the Guardian watchdog task."""
        cmd = self.build_query_command()
        res = self._run_schtasks(cmd)
        res.registered = res.success
        return res

    def _run_schtasks(self, cmd: list[str]) -> WatchdogTaskResult:
        if sys.platform != "win32":
            return WatchdogTaskResult(
                success=False,
                task_name=self.task_name,
                command=cmd,
                error="Windows Task Scheduler is only available on Windows.",
            )
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            return WatchdogTaskResult(
                success=(proc.returncode == 0),
                task_name=self.task_name,
                command=cmd,
                output=(proc.stdout or "").strip(),
                error=(proc.stderr or "").strip(),
            )
        except Exception as exc:
            return WatchdogTaskResult(
                success=False,
                task_name=self.task_name,
                command=cmd,
                error=str(exc),
            )

