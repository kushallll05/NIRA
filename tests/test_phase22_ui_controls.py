"""Phase 22 tests: Control Center UI controls for interaction modes, Windows Hello, and OS watchdog."""

from __future__ import annotations

from PyQt6.QtWidgets import QApplication

from core.bridge import NiraCoreBridge
from core.nira import NiraCore
from memory.store import MemoryStore
from ui.control_center import NiraControlCenterWindow


def test_control_center_snapshot_and_ui_bindings(tmp_path):
    """Control Center must display and sync interaction mode, Windows Hello button, and OS watchdog."""
    app = QApplication.instance() or QApplication([])
    assert app is not None

    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))
    bridge = NiraCoreBridge(core=core)

    snap = bridge.get_control_center_snapshot()
    assert snap["telemetry"]["interaction_mode"] == "normal"
    assert "windows_hello_available" in snap["security"]
    assert snap["security"]["os_watchdog"]["task_name"] == "NIRA_Guardian_Watchdog"

    win = NiraControlCenterWindow(bridge=bridge)
    try:
        win.refresh_all()
        assert win.interaction_mode_combo.currentText() == "normal"
        assert "MODE: NORMAL" in win.telemetry_strip.text()
        assert "NIRA_Guardian_Watchdog" in win.os_watchdog_label.text()
        assert win.windows_hello_btn.text() == "WINDOWS HELLO"

        res = bridge.set_interaction_mode("silent")
        assert res["success"] is True
        win.refresh_all()
        assert win.interaction_mode_combo.currentText() == "silent"
        assert "MODE: SILENT" in win.telemetry_strip.text()
    finally:
        win.close()
        core.stop()
