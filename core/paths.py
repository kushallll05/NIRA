"""Runtime resource and writable storage path resolution for source and frozen Windows builds."""

from __future__ import annotations

import os
from pathlib import Path
import sys


def is_frozen() -> bool:
    """Return True when executing inside a PyInstaller (or frozen) bundle."""
    return bool(getattr(sys, "frozen", False))


def get_repo_root() -> Path:
    """Return the source repository root directory."""
    return Path(__file__).resolve().parent.parent


def get_bundle_dir() -> Path:
    """Return the read-only bundle root containing packaged resources and metadata."""
    meipass = getattr(sys, "_MEIPASS", None)
    if is_frozen() and meipass:
        return Path(meipass).resolve()
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return get_repo_root()


def get_app_dir() -> Path:
    """Return the directory holding the executable (frozen) or repository root (source)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return get_repo_root()


def get_data_dir() -> Path:
    """Return the writable data directory appropriate for source or packaged Windows runs."""
    override = os.getenv("NIRA_DATA_DIR", "").strip()
    if override:
        return Path(override)
    if is_frozen():
        app_dir = get_app_dir()
        app_data = app_dir / "data"
        if app_data.is_dir() or (app_dir / "NIRA.portable").exists():
            return app_data
        local_app_data = os.getenv("LOCALAPPDATA", "").strip()
        base = Path(local_app_data) if local_app_data else (Path.home() / "AppData" / "Local")
        return base / "NIRA" / "data"
    return Path("data")


def resolve_resource(relative_path: str | Path) -> Path:
    """Locate a bundled read-only resource across CWD, app dir, and PyInstaller _MEIPASS."""
    rel = Path(relative_path)
    if rel.is_absolute():
        return rel

    if not is_frozen():
        cwd_candidate = Path.cwd() / rel
        if cwd_candidate.exists():
            return cwd_candidate
        repo_candidate = get_repo_root() / rel
        if repo_candidate.exists():
            return repo_candidate
        return cwd_candidate

    app_candidate = get_app_dir() / rel
    if app_candidate.exists():
        return app_candidate
    bundle_candidate = get_bundle_dir() / rel
    if bundle_candidate.exists():
        return bundle_candidate
    return bundle_candidate


def resolve_data_path(relative_path: str | Path) -> Path:
    """Resolve a writable path under ``data/`` while keeping non-frozen test paths unchanged."""
    rel = Path(relative_path)
    if rel.is_absolute():
        return rel
    parts = rel.parts
    data_root = get_data_dir()
    if parts and parts[0].lower() == "data":
        sub = Path(*parts[1:]) if len(parts) > 1 else Path()
        return data_root / sub
    return data_root / rel


def ensure_runtime_stdio(log_dir: Path | None = None) -> None:
    """Ensure ``sys.stdout`` and ``sys.stderr`` are writable streams in windowed Windows EXEs."""
    if sys.stdout is not None and sys.stderr is not None:
        return

    target_dir = log_dir or (get_data_dir().parent / "logs")
    stream = None
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        log_file = target_dir / "nira_runtime.log"
        stream = open(log_file, "a", encoding="utf-8", buffering=1)
    except OSError:
        try:
            stream = open(os.devnull, "w", encoding="utf-8")
        except OSError:
            return

    if sys.stdout is None:
        sys.stdout = stream
    if sys.stderr is None:
        sys.stderr = stream


def init_frozen_environment() -> Path:
    """Prepare stdio and a writable working directory when running as a frozen Windows app."""
    ensure_runtime_stdio()
    if not is_frozen():
        return get_repo_root()
    data_dir = get_data_dir()
    workspace_dir = data_dir.parent
    workspace_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = workspace_dir / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    ensure_runtime_stdio(log_dir=logs_dir)
    os.chdir(workspace_dir)
    return workspace_dir
