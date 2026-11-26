"""Isolated sandbox workspace for staging and testing evolution changes."""

from __future__ import annotations

from pathlib import Path
import shutil


class SandboxWorkspace:
    """Stages proposed code changes and tests in an isolated directory."""

    def __init__(self, sandbox_root: str | Path = "data/evolution_sandbox") -> None:
        self.sandbox_root = Path(sandbox_root)

    def create(
        self,
        experiment_id: str,
        changes: dict[str, str],
        test_files: dict[str, str] | None = None,
        project_root: str | Path = ".",
    ) -> Path:
        """Create an isolated sandbox directory containing staged changes and tests."""
        exp_dir = self.sandbox_root / experiment_id
        if exp_dir.exists():
            shutil.rmtree(exp_dir, ignore_errors=True)
        exp_dir.mkdir(parents=True, exist_ok=True)

        root = Path(project_root).resolve()

        def _safe_rel(raw_path: str) -> Path:
            p = Path(raw_path)
            if p.is_absolute():
                try:
                    return p.resolve().relative_to(root)
                except ValueError:
                    return Path(p.name)
            return p

        for raw_path, content in changes.items():
            dest = exp_dir / _safe_rel(raw_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")

        for raw_path, content in (test_files or {}).items():
            dest = exp_dir / _safe_rel(raw_path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(content, encoding="utf-8")

        return exp_dir

    def cleanup(self, experiment_id: str) -> None:
        """Remove the sandbox directory for a completed experiment."""
        exp_dir = self.sandbox_root / experiment_id
        if exp_dir.exists():
            shutil.rmtree(exp_dir, ignore_errors=True)

