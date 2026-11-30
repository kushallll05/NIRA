# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller specification for building standalone NIRA Windows bundle (dist/NIRA/NIRA.exe)."""

import os
from pathlib import Path
import sys

from PyInstaller.utils.hooks import collect_all, copy_metadata

SPEC_DIR = Path(SPECPATH).resolve()
REPO_ROOT = SPEC_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from distribution.build_config import (  # noqa: E402
    APP_NAME,
    EXCLUDES,
    HIDDEN_IMPORTS,
    collect_datas,
)

datas = collect_datas(REPO_ROOT)
binaries = []
hiddenimports = list(HIDDEN_IMPORTS)

# Bundle runtime binaries/data/metadata needed by voice/audio/SSL libraries
for pkg_name in ("certifi", "imageio_ffmpeg", "faster_whisper", "ctranslate2", "vosk", "sounddevice", "edge_tts"):
    try:
        pkg_datas, pkg_bins, pkg_hidden = collect_all(pkg_name)
        datas.extend(pkg_datas)
        binaries.extend(pkg_bins)
        hiddenimports.extend(pkg_hidden)
    except Exception:
        pass

for dist_pkg in ("edge-tts", "faster-whisper", "imageio-ffmpeg", "PyQt6"):
    try:
        datas.extend(copy_metadata(dist_pkg))
    except Exception:
        pass

hiddenimports = sorted(set(hiddenimports))
console_mode = os.getenv("NIRA_BUILD_CONSOLE", "").strip().lower() in {"1", "true", "yes"}

a = Analysis(
    [str(REPO_ROOT / "main.py")],
    pathex=[str(REPO_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=list(EXCLUDES),
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=console_mode,
    disable_windowed_traceback=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name=APP_NAME,
)

