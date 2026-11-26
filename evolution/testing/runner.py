"""Sandbox test runner for verifying evolution experiments before deployment."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys
from typing import Callable


@dataclass
class SandboxTestOutcome:
    passed: bool
    output: str
    exit_code: int = 0


class SandboxTestRunner:
    """Runs pytest inside an isolated sandbox workspace (or a custom test hook)."""

    def __init__(self, timeout_seconds: float = 30.0) -> None:
        self.timeout_seconds = timeout_seconds

    def run(
        self,
        sandbox_dir: str | Path,
        custom_runner: Callable[[Path], bool] | None = None,
    ) -> SandboxTestOutcome:
        sb_path = Path(sandbox_dir)
        if not sb_path.is_dir():
            return SandboxTestOutcome(
                passed=False,
                output=f"Sandbox directory does not exist: {sb_path}",
                exit_code=-1,
            )

        if custom_runner is not None:
            try:
                ok = bool(custom_runner(sb_path))
                return SandboxTestOutcome(
                    passed=ok,
                    output="Custom sandbox test passed." if ok else "Custom sandbox test failed.",
                    exit_code=0 if ok else 1,
                )
            except Exception as exc:
                return SandboxTestOutcome(
                    passed=False,
                    output=f"Custom sandbox test error: {exc}",
                    exit_code=1,
                )

        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=str(sb_path),
                capture_output=True,
                text=True,
                timeout=self.timeout_seconds,
            )
            combined = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
            return SandboxTestOutcome(
                passed=proc.returncode == 0,
                output=combined.strip(),
                exit_code=proc.returncode,
            )
        except subprocess.TimeoutExpired:
            return SandboxTestOutcome(
                passed=False,
                output=f"Sandbox tests timed out after {self.timeout_seconds}s.",
                exit_code=-1,
            )
        except Exception as exc:
            return SandboxTestOutcome(
                passed=False,
                output=f"Sandbox test execution error: {exc}",
                exit_code=-1,
            )

