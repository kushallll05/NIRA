"""Comprehensive tests for Phase 18: Windows Packaging & Frozen Runtime Paths."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import sys
import zipfile

import pytest

from core.identity.identity import read_app_version
from core.nira import NiraCore
from core.paths import (
    ensure_runtime_stdio,
    get_app_dir,
    get_bundle_dir,
    get_data_dir,
    init_frozen_environment,
    is_frozen,
    resolve_data_path,
    resolve_resource,
)
from guardian.supervisor import SupervisorConfig, default_supervisor_command
from main import main as nira_main, parse_args
from distribution.build_config import (
    APP_NAME,
    EXCLUDES,
    HIDDEN_IMPORTS,
    build_pyinstaller_command,
    check_packaging_readiness,
    create_portable_zip,
    verify_built_bundle,
)
from scripts.build_windows import main as build_cli_main
from security.authorization.authorization import AuthorizationEngine


def test_source_mode_paths_and_packaging_readiness():
    assert is_frozen() is False
    assert resolve_resource("VERSION").is_file()
    assert resolve_resource("config/permissions.json").is_file()
    assert (resolve_resource("ui/static") / "index.html").is_file()
    assert resolve_data_path("data/vault") == Path("data/vault")
    assert default_supervisor_command() == [sys.executable, "main.py"]

    readiness = check_packaging_readiness()
    assert readiness["ready"] is True
    assert readiness["missing_resources"] == []
    assert readiness["version"] == read_app_version()

    # Verify every configured hidden import exists in the environment
    missing_mods = [
        mod
        for mod in HIDDEN_IMPORTS
        if importlib.util.find_spec(mod) is None
    ]
    assert missing_mods == []
    assert "pytest" in EXCLUDES


def test_frozen_installed_paths_stdio_and_config_resolution(tmp_path, monkeypatch):
    bundle_dir = tmp_path / "bundle_internal"
    app_dir = tmp_path / "ProgramFiles_NIRA"
    local_app = tmp_path / "LocalAppData"
    other_cwd = tmp_path / "random_cwd"
    other_cwd.mkdir(parents=True)
    app_dir.mkdir(parents=True)
    bundle_dir.mkdir(parents=True)
    (bundle_dir / "config").mkdir()
    (bundle_dir / "ui" / "static").mkdir(parents=True)

    (bundle_dir / "VERSION").write_text("9.8.7\n", encoding="utf-8")
    (bundle_dir / "config" / "permissions.json").write_text(
        json.dumps({"risk_policies": {"safe": "allow"}, "tool_policies": {}}),
        encoding="utf-8",
    )
    (bundle_dir / "ui" / "static" / "index.html").write_text("<h1>OK</h1>", encoding="utf-8")
    (bundle_dir / ".env").write_text("NIRA_TEST_BUNDLE_ENV=from_bundle\n", encoding="utf-8")

    fake_exe = app_dir / "NIRA.exe"
    fake_exe.write_bytes(b"MZ")

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_dir), raising=False)
    monkeypatch.setattr(sys, "executable", str(fake_exe))
    monkeypatch.setenv("LOCALAPPDATA", str(local_app))
    monkeypatch.delenv("NIRA_DATA_DIR", raising=False)
    monkeypatch.delenv("NIRA_TEST_BUNDLE_ENV", raising=False)
    monkeypatch.chdir(other_cwd)

    assert is_frozen() is True
    assert get_app_dir() == app_dir.resolve()
    assert get_bundle_dir() == bundle_dir.resolve()
    assert get_data_dir() == local_app / "NIRA" / "data"
    assert resolve_data_path("data/vault") == local_app / "NIRA" / "data" / "vault"

    # Resource loading works from _MEIPASS regardless of CWD
    assert read_app_version() == "9.8.7"
    auth = AuthorizationEngine.from_file("config/permissions.json")
    assert auth.risk_policies["safe"] == "allow"
    assert (resolve_resource("ui/static") / "index.html").is_file()

    # Supervisor command points directly at frozen executable without "main.py"
    assert default_supervisor_command() == [str(fake_exe)]
    assert SupervisorConfig().command == [str(fake_exe)]

    # Dotenv loads from bundle/app paths when CWD lacks .env
    NiraCore._load_dotenv_if_present()
    assert os.environ.get("NIRA_TEST_BUNDLE_ENV") == "from_bundle"

    # Portable sentinel switches data directory cleanly next to EXE
    (app_dir / "NIRA.portable").write_text("1", encoding="utf-8")
    assert get_data_dir() == app_dir / "data"
    (app_dir / "NIRA.portable").unlink()

    # Windowed EXE stdio redirection & writable workspace bootstrap
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    workspace = init_frozen_environment()
    try:
        assert workspace == local_app / "NIRA"
        assert Path.cwd() == workspace.resolve()
        assert (workspace / "data").is_dir()
        assert (workspace / "logs").is_dir()
        assert sys.stdout is not None
        assert sys.stderr is not None
        print("frozen stdout test")
    finally:
        # Close redirected file streams cleanly so tmp_path cleanup succeeds on Windows
        stdout_obj = sys.stdout
        stderr_obj = sys.stderr
        if stdout_obj is not None and hasattr(stdout_obj, "close"):
            stdout_obj.close()
        if stderr_obj is not None and stderr_obj is not stdout_obj and hasattr(stderr_obj, "close"):
            stderr_obj.close()
        monkeypatch.chdir(other_cwd)


def test_ensure_runtime_stdio_when_only_stderr_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stderr", None)
    try:
        ensure_runtime_stdio(log_dir=tmp_path / "logs")
        assert sys.stderr is not None
        assert (tmp_path / "logs" / "nira_runtime.log").is_file()
    finally:
        if sys.stderr is not None and hasattr(sys.stderr, "close"):
            sys.stderr.close()


def test_main_cli_parsing_and_version_output(tmp_path):
    args = parse_args(["--safe-mode", "--supervisor", "--version"])
    assert args.safe_mode is True
    assert args.supervisor is True
    assert args.version is True

    out_file = tmp_path / "ver.txt"
    rc = nira_main(["--version", "--out", str(out_file)])
    assert rc == 0
    assert read_app_version() in out_file.read_text(encoding="utf-8")


def test_verify_built_bundle_create_portable_zip_and_cli_check(tmp_path):
    dist_bundle = tmp_path / "dist" / APP_NAME
    internal = dist_bundle / "_internal"
    (internal / "config").mkdir(parents=True)
    (internal / "ui" / "static").mkdir(parents=True)

    (dist_bundle / "NIRA.exe").write_bytes(b"MZ")
    (internal / "VERSION").write_text(f"{read_app_version()}\n", encoding="utf-8")
    (internal / "config" / "permissions.json").write_text("{}", encoding="utf-8")
    (internal / "ui" / "static" / "index.html").write_text("<html/>", encoding="utf-8")
    (internal / ".env.example").write_text("NIRA_MODEL_MODE=local\n", encoding="utf-8")

    ok, issues = verify_built_bundle(dist_bundle, run_version_probe=False)
    assert ok is True
    assert issues == []

    # Removing a required bundled asset fails verification accurately
    (internal / "VERSION").unlink()
    bad_ok, bad_issues = verify_built_bundle(dist_bundle, run_version_probe=False)
    assert bad_ok is False
    assert any("VERSION" in issue for issue in bad_issues)
    (internal / "VERSION").write_text(f"{read_app_version()}\n", encoding="utf-8")

    # Portable archive generation packages full bundle with NIRA.portable marker
    zip_path = create_portable_zip(dist_bundle)
    assert zip_path.is_file()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = set(zf.namelist())
        assert "NIRA/NIRA.exe" in names
        assert "NIRA/NIRA.portable" in names
        assert "NIRA/_internal/config/permissions.json" in names

    # Check build command shape & --check-only CLI
    cmd = build_pyinstaller_command()
    assert "-m" in cmd and "PyInstaller" in cmd and str(cmd[-3]).endswith("nira.spec")
    assert build_cli_main(["--check-only"]) == 0
