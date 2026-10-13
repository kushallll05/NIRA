from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.runtime import NiraRuntime


@dataclass
class IntegrityReport:
    healthy: bool
    checks: dict[str, bool] = field(default_factory=dict)
    issues: list[str] = field(default_factory=list)


class IntegrityChecker:
    def __init__(
        self,
        runtime: "NiraRuntime",
        protected_files: dict[str, str] | None = None,
    ) -> None:
        self._runtime = runtime
        self._previous_tick_count: int | None = None
        self._baselines: dict[str, str] = {}
        if protected_files:
            self._baselines.update(protected_files)

    def register_baseline(self, path: str | Path, expected_hash: str | None = None) -> str:
        p = Path(path)
        if not p.is_file():
            raise FileNotFoundError(f"File not found: {path}")
        if expected_hash is None:
            content = p.read_bytes()
            expected_hash = hashlib.sha256(content).hexdigest()
        self._baselines[str(p.resolve())] = expected_hash
        return expected_hash

    def verify_file(self, path: str | Path) -> tuple[bool, str]:
        p = Path(path)
        resolved = str(p.resolve())
        if not p.exists():
            return False, f"Protected file missing: {p}"
        try:
            content = p.read_bytes()
            if p.suffix.lower() == ".json":
                json.loads(content.decode("utf-8"))
        except Exception as err:
            return False, f"File {p.name} corrupted or malformed: {err}"

        if resolved in self._baselines:
            actual = hashlib.sha256(content).hexdigest()
            if actual != self._baselines[resolved]:
                return False, f"Integrity violation in {p.name}: checksum mismatch."
        return True, ""

    def check(self) -> IntegrityReport:
        checks: dict[str, bool] = {}
        issues: list[str] = []

        flag_ok = self._check_flag_consistency()
        checks["runtime_flag_consistent"] = flag_ok
        if not flag_ok:
            issues.append("Runtime claims running=True but tick_count=0 or _started_at is None.")

        tick_ok = self._check_tick_advancing()
        checks["tick_count_advancing"] = tick_ok
        if not tick_ok and self._runtime.is_running:
            issues.append("Tick count has not advanced since last check — loop may be stalled.")

        uptime_ok = self._check_uptime()
        checks["uptime_positive"] = uptime_ok
        if not uptime_ok:
            issues.append(f"Uptime is negative ({self._runtime.uptime:.3f}s).")

        for file_path in list(self._baselines.keys()):
            valid, msg = self.verify_file(file_path)
            check_name = f"file_integrity_{Path(file_path).name}"
            checks[check_name] = valid
            if not valid:
                issues.append(msg)

        return IntegrityReport(
            healthy=all(checks.values()),
            checks=checks,
            issues=issues,
        )

    def _check_flag_consistency(self) -> bool:
        if not self._runtime.is_running:
            return True
        return (
            self._runtime._started_at is not None  # noqa: SLF001
            and self._runtime.tick_count > 0
        )

    def _check_tick_advancing(self) -> bool:
        current = self._runtime.tick_count
        if self._previous_tick_count is None:
            self._previous_tick_count = current
            return True
        if not self._runtime.is_running:
            self._previous_tick_count = current
            return True
        advanced = current > self._previous_tick_count
        self._previous_tick_count = current
        return advanced

    def _check_uptime(self) -> bool:
        return self._runtime.uptime >= 0.0

