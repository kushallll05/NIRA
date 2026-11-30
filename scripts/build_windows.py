"""Build and verify the standalone Windows PyInstaller distribution for NIRA."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from distribution.build_config import (  # noqa: E402
    APP_NAME,
    build_pyinstaller_command,
    check_packaging_readiness,
    create_portable_zip,
    verify_built_bundle,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build NIRA standalone Windows bundle")
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Validate resources and dependencies without running PyInstaller",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Validate an existing dist/NIRA bundle without rebuilding",
    )
    parser.add_argument(
        "--zip",
        action="store_true",
        help="Also generate a portable dist/NIRA-<version>-win64-portable.zip archive",
    )
    parser.add_argument(
        "--no-clean",
        action="store_true",
        help="Skip PyInstaller --clean flag for faster incremental rebuilds",
    )
    parser.add_argument(
        "--dist-dir",
        default=str(REPO_ROOT / "dist" / APP_NAME),
        help="Target dist bundle directory",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    bundle_dir = Path(args.dist_dir)

    if args.verify_only:
        ok, issues = verify_built_bundle(bundle_dir, run_version_probe=True)
        print(json.dumps({"bundle_dir": str(bundle_dir), "valid": ok, "issues": issues}, indent=2))
        return 0 if ok else 1

    readiness = check_packaging_readiness(REPO_ROOT)
    print(json.dumps(readiness, indent=2))
    if args.check_only:
        return 0 if readiness["ready"] else 1

    if not readiness["ready"]:
        print("[Build] Missing required runtime resources or packages.", file=sys.stderr)
        return 1

    if not readiness["pyinstaller_installed"]:
        print(
            "[Build] PyInstaller is not installed in the active environment. "
            "Install it with: .venv\\Scripts\\python.exe -m pip install -r requirements-packaging.txt",
            file=sys.stderr,
        )
        return 2

    cmd = build_pyinstaller_command(clean=not args.no_clean)
    print(f"[Build] Running: {' '.join(cmd)}", flush=True)
    proc = subprocess.run(cmd, cwd=str(REPO_ROOT))
    if proc.returncode != 0:
        return proc.returncode

    ok, issues = verify_built_bundle(bundle_dir, run_version_probe=True)
    if not ok:
        for issue in issues:
            print(f"[Verify ERROR] {issue}", file=sys.stderr)
        return 1

    print(f"[Build] Verified standalone bundle at: {bundle_dir}", flush=True)
    if args.zip:
        archive = create_portable_zip(bundle_dir)
        print(f"[Build] Created portable archive: {archive}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
