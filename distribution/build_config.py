"""Central configuration and verification for standalone Windows PyInstaller builds."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Any
import zipfile

from core.identity.identity import read_app_version
from core.paths import get_repo_root

APP_NAME = "NIRA"
EXECUTABLE_NAME = "NIRA.exe"
PUBLISHER = "NIRA Project"

BUNDLE_DATA_SPECS: tuple[tuple[str, str], ...] = (
    ("VERSION", "."),
    ("config/permissions.json", "config"),
    (".env.example", "."),
    ("ui/static", "ui/static"),
    ("model_capabilities.yaml", "."),
)

HIDDEN_IMPORTS: tuple[str, ...] = (
    "autonomy.controller",
    "autonomy.initiative.engine",
    "core.paths",
    "ctranslate2",
    "edge_tts",
    "evolution.engine",
    "faster_whisper",
    "guardian.os_watchdog",
    "guardian.supervisor",
    "huggingface_hub",
    "imageio_ffmpeg",
    "learning.demonstration.extractor",
    "learning.demonstration.recorder",
    "learning.demonstration.runner",
    "learning.demonstration.storage",
    "learning.experience.journal",
    "learning.experience.models",
    "learning.experience.reflector",
    "perception.routing",
    "perception.vision",
    "playwright.sync_api",
    "pygame",
    "pythoncom",
    "pyttsx3.drivers",
    "pyttsx3.drivers.sapi5",
    "pywintypes",
    "scipy.signal",
    "security.authentication.session",
    "security.authentication.speaker",
    "security.authentication.windows_hello",
    "sounddevice",
    "tools.communication.connectors",
    "tools.communication.controller",
    "tools.communication.routing",
    "tools.communication.tools",
    "tools.learning.tools",
    "ui.control_center",
    "ui.guardian_bridge",
    "voice.controller",
    "voice.pipeline",
    "voice.run_voice",
    "voice.wake_word",
    "vosk",
    "win32api",
    "win32con",
    "win32crypt",
    "win32gui",
    "win32process",
    "yaml",
)

EXCLUDES: tuple[str, ...] = (
    "pytest",
    "_pytest",
    "pip",
)


def get_app_version() -> str:
    """Return authoritative version string from repository VERSION."""
    return read_app_version()


def collect_datas(repo_root: Path | None = None) -> list[tuple[str, str]]:
    """Collect existing source resource paths and PyInstaller destination folders."""
    root = Path(repo_root) if repo_root is not None else get_repo_root()
    items: list[tuple[str, str]] = []
    for src_rel, dest in BUNDLE_DATA_SPECS:
        src_path = root / src_rel
        if src_path.exists():
            items.append((str(src_path), dest))
    return items


def check_packaging_readiness(repo_root: Path | None = None) -> dict[str, Any]:
    """Audit repository files and build dependencies required for Windows packaging."""
    root = Path(repo_root) if repo_root is not None else get_repo_root()
    missing_resources: list[str] = []
    for src_rel, _dest in BUNDLE_DATA_SPECS:
        if not (root / src_rel).exists():
            missing_resources.append(src_rel)

    entry = root / "main.py"
    if not entry.is_file():
        missing_resources.append("main.py")

    pyinstaller_ready = importlib.util.find_spec("PyInstaller") is not None
    runtime_modules = [
        mod
        for mod in ("PyQt6", "requests", "playwright", "edge_tts", "faster_whisper", "pyttsx3", "sounddevice", "numpy", "scipy", "win32gui")
    ]
    available_runtime = {mod: importlib.util.find_spec(mod) is not None for mod in runtime_modules}

    return {
        "ready": len(missing_resources) == 0 and all(available_runtime.values()),
        "app_name": APP_NAME,
        "version": get_app_version(),
        "entrypoint": str(entry),
        "pyinstaller_installed": pyinstaller_ready,
        "missing_resources": missing_resources,
        "hidden_import_count": len(HIDDEN_IMPORTS),
        "runtime_modules": available_runtime,
    }


def _find_bundled_file(bundle_dir: Path, rel_path: str) -> Path | None:
    for base in (bundle_dir, bundle_dir / "_internal"):
        candidate = base / rel_path
        if candidate.exists():
            return candidate
    return None


def verify_built_bundle(
    bundle_dir: Path,
    run_version_probe: bool = True,
) -> tuple[bool, list[str]]:
    """Validate an assembled dist/NIRA directory for executable & resource completeness."""
    root = Path(bundle_dir)
    issues: list[str] = []

    exe_path = root / EXECUTABLE_NAME
    if not exe_path.is_file():
        issues.append(f"Missing executable: {exe_path}")

    for required in ("VERSION", "config/permissions.json", "ui/static/index.html", ".env.example"):
        if _find_bundled_file(root, required) is None:
            issues.append(f"Missing bundled resource: {required}")

    if run_version_probe and exe_path.is_file():
        expected_ver = get_app_version()
        with tempfile.TemporaryDirectory() as tmp_dir:
            probe_out = Path(tmp_dir) / "version_probe.txt"
            try:
                proc = subprocess.run(
                    [str(exe_path), "--version", "--out", str(probe_out)],
                    capture_output=True,
                    text=True,
                    timeout=15,
                )
                file_text = probe_out.read_text(encoding="utf-8").strip() if probe_out.is_file() else ""
                out = (file_text or (proc.stdout or "") + "\n" + (proc.stderr or "")).strip()
                if proc.returncode != 0:
                    issues.append(f"NIRA.exe --version exited with code {proc.returncode}: {out}")
                elif expected_ver not in out:
                    issues.append(f"Expected version '{expected_ver}' in '--version' output, got: '{out}'")
            except Exception as exc:
                issues.append(f"Failed executing '{exe_path} --version': {exc}")

    return len(issues) == 0, issues


def create_portable_zip(
    bundle_dir: Path,
    output_zip: Path | None = None,
    portable_marker: bool = True,
) -> Path:
    """Package a verified dist/NIRA bundle folder into a portable Windows ZIP archive."""
    src = Path(bundle_dir)
    if not src.is_dir():
        raise FileNotFoundError(f"Bundle directory does not exist: {src}")

    version = get_app_version()
    target = (
        Path(output_zip)
        if output_zip is not None
        else src.parent / f"{APP_NAME}-{version}-win64-portable.zip"
    )
    target.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for file_path in sorted(src.rglob("*")):
            if file_path.is_file():
                rel = file_path.relative_to(src)
                zf.write(file_path, Path(APP_NAME) / rel)
        if portable_marker and not (src / "NIRA.portable").exists():
            zf.writestr(f"{APP_NAME}/NIRA.portable", "portable=1\n")
    return target


def build_pyinstaller_command(
    spec_path: Path | None = None,
    clean: bool = True,
) -> list[str]:
    """Construct the exact PyInstaller CLI command using the workspace interpreter."""
    spec = Path(spec_path) if spec_path is not None else (get_repo_root() / "distribution" / "nira.spec")
    cmd = [sys.executable, "-m", "PyInstaller", str(spec), "--noconfirm"]
    if clean:
        cmd.append("--clean")
    return cmd

