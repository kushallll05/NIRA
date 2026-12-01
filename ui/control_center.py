"""Unified PyQt6 Desktop Control Center for NIRA (Phase 15 Advanced Frontend)."""

from __future__ import annotations

from html import escape
from typing import Any

from PyQt6.QtCore import QPoint, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ui.preferences import (
    MAX_ORB_OPACITY,
    MAX_ORB_SIZE,
    MIN_ORB_OPACITY,
    MIN_ORB_SIZE,
    OrbPreferences,
    UIPreferencesStore,
)


class ControlActionWorker(QThread):
    """Execute bridge mutations asynchronously off the PyQt6 UI thread."""

    finished_action = pyqtSignal(str, dict)

    def __init__(self, action_name: str, fn, *args, **kwargs):
        super().__init__()
        self.action_name = action_name
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self):
        try:
            result = self.fn(*self.args, **self.kwargs)
            if not isinstance(result, dict):
                result = {"success": bool(result), "message": str(result)}
        except Exception as exc:
            result = {"success": False, "error": str(exc)}
        self.finished_action.emit(self.action_name, result)


class NiraControlCenterWindow(QWidget):
    """Obsidian/Lime HUD Desktop Control Center connected to real NIRA backend modules."""

    BG = "#111111"
    SURFACE = "#1A1A17"
    PAPER = "#F0EEE5"
    INK = "#111111"
    ACCENT = "#C6FF00"
    BORDER = "#F0EEE5"
    MUTED = "#888880"
    WARN = "#FF9F1C"
    DANGER = "#FF3B30"

    def __init__(
        self,
        bridge,
        orb=None,
        preferences_store: UIPreferencesStore | None = None,
    ):
        super().__init__()
        self.bridge = bridge
        self.orb = orb
        self.preferences_store = preferences_store or (
            getattr(orb, "preferences_store", None) or UIPreferencesStore()
        )
        self.old_pos = QPoint()
        self.action_worker: ControlActionWorker | None = None
        self._last_snapshot: dict[str, Any] = {}

        self.refresh_timer = QTimer(self)
        self.refresh_timer.setInterval(2000)
        self.refresh_timer.timeout.connect(self.refresh_if_visible)

        self.init_ui()
        self.refresh_all()
        self.refresh_timer.start()

    def init_ui(self):
        self.setWindowTitle("NIRA // CONTROL CENTER")
        self.resize(860, 620)
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(0)

        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame {{ background-color: {self.BG}; border: 2px solid {self.BORDER}; }}"
        )
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header
        header = QWidget()
        header.setFixedHeight(48)
        header.setStyleSheet(f"background-color: {self.ACCENT}; border: none;")
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(14, 0, 10, 0)

        title = QLabel("NIRA_ / CONTROL CENTER")
        title.setStyleSheet(
            f"color: {self.INK}; font-family: Consolas; font-size: 13px; font-weight: bold; border: none;"
        )

        self.header_status_label = QLabel("● HEALTHY")
        self.header_status_label.setStyleSheet(
            f"color: {self.INK}; font-family: Consolas; font-size: 10px; font-weight: bold; border: none;"
        )

        refresh_btn = self._make_header_btn("[SYNC]", "Refresh live telemetry", self.refresh_all)
        close_btn = self._make_header_btn("[X]", "Close Control Center", self.close)

        h_layout.addWidget(title)
        h_layout.addStretch()
        h_layout.addWidget(self.header_status_label)
        h_layout.addSpacing(8)
        h_layout.addWidget(refresh_btn)
        h_layout.addSpacing(4)
        h_layout.addWidget(close_btn)
        layout.addWidget(header)

        # Telemetry Ribbon
        self.telemetry_strip = QLabel("  INITIALIZING TELEMETRY...")
        self.telemetry_strip.setFixedHeight(30)
        self.telemetry_strip.setStyleSheet(
            f"""
            background: {self.BG};
            color: {self.ACCENT};
            border: none;
            border-bottom: 2px solid {self.BORDER};
            font-family: Consolas;
            font-size: 10px;
            font-weight: bold;
            padding: 0 10px;
            """
        )
        layout.addWidget(self.telemetry_strip)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            f"""
            QTabWidget::pane {{
                border: none;
                background: {self.BG};
            }}
            QTabBar::tab {{
                background: {self.SURFACE};
                color: {self.PAPER};
                border: 1px solid {self.MUTED};
                padding: 7px 14px;
                font-family: Consolas;
                font-size: 11px;
                font-weight: bold;
            }}
            QTabBar::tab:selected {{
                background: {self.ACCENT};
                color: {self.INK};
                border: 1px solid {self.ACCENT};
            }}
            """
        )
        self.tabs.addTab(self._build_goals_tab(), "GOALS & PLANS")
        self.tabs.addTab(self._build_intelligence_tab(), "MEMORY & INTEL")
        self.tabs.addTab(self._build_guardian_tab(), "GUARDIAN & SAFETY")
        self.tabs.addTab(self._build_evolution_hud_tab(), "EVOLUTION & HUD")
        layout.addWidget(self.tabs, 1)

        # Footer action status
        self.action_status_label = QLabel("READY")
        self.action_status_label.setFixedHeight(28)
        self.action_status_label.setStyleSheet(
            f"""
            background: {self.BG};
            color: {self.MUTED};
            border: none;
            border-top: 2px solid {self.BORDER};
            font-family: Consolas;
            font-size: 10px;
            padding: 0 12px;
            """
        )
        layout.addWidget(self.action_status_label)

        outer.addWidget(frame)

    def _make_header_btn(self, label: str, tooltip: str, handler) -> QPushButton:
        btn = QPushButton(label)
        btn.setFixedHeight(30)
        btn.setToolTip(tooltip)
        btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {self.BG};
                color: {self.ACCENT};
                border: 2px solid {self.BG};
                font-family: Consolas;
                font-size: 11px;
                font-weight: bold;
                padding: 0 8px;
            }}
            QPushButton:hover {{
                background: {self.PAPER};
                color: {self.INK};
            }}
            """
        )
        btn.clicked.connect(handler)
        return btn

    def _make_action_btn(self, label: str, handler, variant: str = "accent") -> QPushButton:
        btn = QPushButton(label)
        btn.setFixedHeight(30)
        if variant == "danger":
            bg, fg, border = self.DANGER, "#FFFFFF", self.DANGER
        elif variant == "warn":
            bg, fg, border = self.WARN, self.INK, self.WARN
        elif variant == "paper":
            bg, fg, border = self.BG, self.PAPER, self.PAPER
        else:
            bg, fg, border = self.ACCENT, self.INK, self.ACCENT
        btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {bg};
                color: {fg};
                border: 1px solid {border};
                font-family: Consolas;
                font-size: 10px;
                font-weight: bold;
                padding: 0 10px;
            }}
            QPushButton:hover {{
                background: {self.PAPER};
                color: {self.INK};
            }}
            QPushButton:disabled {{
                background: {self.SURFACE};
                color: {self.MUTED};
                border: 1px solid {self.MUTED};
            }}
            """
        )
        btn.clicked.connect(handler)
        return btn

    def _make_browser(self) -> QTextBrowser:
        browser = QTextBrowser()
        browser.setReadOnly(True)
        browser.setStyleSheet(
            f"""
            QTextBrowser {{
                background: {self.SURFACE};
                color: {self.PAPER};
                border: 1px solid {self.MUTED};
                font-family: Consolas;
                font-size: 11px;
                padding: 8px;
            }}
            """
        )
        return browser

    def _combo_style(self) -> str:
        return (
            f"QComboBox {{ background: {self.SURFACE}; color: {self.PAPER}; "
            f"border: 1px solid {self.MUTED}; font-family: Consolas; font-size: 11px; padding: 4px 8px; }}"
            f"QComboBox QAbstractItemView {{ background: {self.BG}; color: {self.PAPER}; selection-background-color: {self.ACCENT}; selection-color: {self.INK}; }}"
        )

    def _group_style(self) -> str:
        return (
            f"QGroupBox {{ color: {self.ACCENT}; border: 1px solid {self.MUTED}; "
            f"margin-top: 8px; padding-top: 12px; font-family: Consolas; font-size: 11px; font-weight: bold; }}"
            f"QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}"
        )

    # --- Tab Builders ---

    def _build_goals_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Autonomy & Goal Actions
        ctrl_row = QHBoxLayout()
        lbl = QLabel("AUTONOMY:")
        lbl.setStyleSheet(f"color: {self.PAPER}; font-family: Consolas; font-size: 11px; font-weight: bold;")
        self.autonomy_combo = QComboBox()
        self.autonomy_combo.addItems(["manual", "assisted", "autonomous", "full_initiative"])
        self.autonomy_combo.setStyleSheet(self._combo_style())
        self.apply_autonomy_btn = self._make_action_btn("SET AUTONOMY", self._on_set_autonomy)

        mode_lbl = QLabel("MODE:")
        mode_lbl.setStyleSheet(f"color: {self.PAPER}; font-family: Consolas; font-size: 11px; font-weight: bold;")
        self.interaction_mode_combo = QComboBox()
        self.interaction_mode_combo.addItems(["normal", "silent", "voice", "dnd", "private"])
        self.interaction_mode_combo.setStyleSheet(self._combo_style())
        self.apply_mode_btn = self._make_action_btn("SET MODE", self._on_set_interaction_mode)

        self.goal_select_combo = QComboBox()
        self.goal_select_combo.setStyleSheet(self._combo_style())
        self.cancel_goal_btn = self._make_action_btn("CANCEL GOAL", self._on_cancel_goal, variant="warn")

        ctrl_row.addWidget(lbl)
        ctrl_row.addWidget(self.autonomy_combo)
        ctrl_row.addWidget(self.apply_autonomy_btn)
        ctrl_row.addSpacing(8)
        ctrl_row.addWidget(mode_lbl)
        ctrl_row.addWidget(self.interaction_mode_combo)
        ctrl_row.addWidget(self.apply_mode_btn)
        ctrl_row.addSpacing(12)
        ctrl_row.addWidget(self.goal_select_combo, 1)
        ctrl_row.addWidget(self.cancel_goal_btn)
        layout.addLayout(ctrl_row)

        self.goals_display = self._make_browser()
        layout.addWidget(self.goals_display, 2)

        # Initiative Suggestions box
        sug_box = QGroupBox("PROACTIVE SUGGESTIONS")
        sug_box.setStyleSheet(self._group_style())
        sug_layout = QVBoxLayout(sug_box)
        sug_ctrl = QHBoxLayout()
        self.suggestion_combo = QComboBox()
        self.suggestion_combo.setStyleSheet(self._combo_style())
        self.accept_sug_btn = self._make_action_btn("ACCEPT", self._on_accept_suggestion)
        self.dismiss_sug_btn = self._make_action_btn("DISMISS", self._on_dismiss_suggestion, variant="paper")
        sug_ctrl.addWidget(self.suggestion_combo, 1)
        sug_ctrl.addWidget(self.accept_sug_btn)
        sug_ctrl.addWidget(self.dismiss_sug_btn)
        sug_layout.addLayout(sug_ctrl)

        self.suggestions_display = self._make_browser()
        self.suggestions_display.setMaximumHeight(120)
        sug_layout.addWidget(self.suggestions_display)
        layout.addWidget(sug_box)

        return tab

    def _build_intelligence_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        self.intel_summary_label = QLabel("SESSION / TAVILY: loading...")
        self.intel_summary_label.setStyleSheet(
            f"color: {self.ACCENT}; font-family: Consolas; font-size: 11px; font-weight: bold;"
        )
        layout.addWidget(self.intel_summary_label)

        search_row = QHBoxLayout()
        self.memory_search_input = QLineEdit()
        self.memory_search_input.setPlaceholderText("Search long-term memories (empty = recent)...")
        self.memory_search_input.setStyleSheet(
            f"QLineEdit {{ background: {self.SURFACE}; color: {self.PAPER}; border: 1px solid {self.MUTED}; padding: 5px 8px; font-family: Consolas; font-size: 11px; }}"
        )
        self.memory_search_input.returnPressed.connect(self._on_search_memories)
        self.memory_search_btn = self._make_action_btn("SEARCH MEMORY", self._on_search_memories)
        search_row.addWidget(self.memory_search_input, 1)
        search_row.addWidget(self.memory_search_btn)
        layout.addLayout(search_row)

        self.memories_display = self._make_browser()
        layout.addWidget(self.memories_display, 1)

        wf_row = QHBoxLayout()
        self.workflow_combo = QComboBox()
        self.workflow_combo.setStyleSheet(self._combo_style())
        self.run_workflow_btn = self._make_action_btn("RUN WORKFLOW", self._on_run_workflow)
        wf_row.addWidget(self.workflow_combo, 1)
        wf_row.addWidget(self.run_workflow_btn)
        layout.addLayout(wf_row)

        self.knowledge_exp_display = self._make_browser()
        layout.addWidget(self.knowledge_exp_display, 1)

        return tab

    def _build_guardian_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        self.guardian_summary_label = QLabel("GUARDIAN: loading...")
        self.guardian_summary_label.setWordWrap(True)
        self.guardian_summary_label.setStyleSheet(
            f"color: {self.PAPER}; font-family: Consolas; font-size: 11px; font-weight: bold;"
        )
        layout.addWidget(self.guardian_summary_label)

        safety_row = QHBoxLayout()
        self.safe_mode_btn = self._make_action_btn("ENABLE SAFE MODE", self._on_toggle_safe_mode, variant="warn")
        self.emergency_stop_btn = self._make_action_btn("EMERGENCY STOP", self._on_emergency_stop, variant="danger")
        self.backup_db_btn = self._make_action_btn("BACKUP DATABASES", self._on_backup_db, variant="paper")
        safety_row.addWidget(self.safe_mode_btn)
        safety_row.addWidget(self.emergency_stop_btn)
        safety_row.addWidget(self.backup_db_btn)
        safety_row.addStretch()
        layout.addLayout(safety_row)

        # Perception & Approvals row
        perc_box = QGroupBox("PERCEPTION & PENDING APPROVALS")
        perc_box.setStyleSheet(self._group_style())
        perc_layout = QVBoxLayout(perc_box)

        p_row = QHBoxLayout()
        self.perception_state_label = QLabel("SCREEN: OFF | CAMERA: OFF")
        self.perception_state_label.setStyleSheet(
            f"color: {self.PAPER}; font-family: Consolas; font-size: 10px; font-weight: bold;"
        )
        self.grant_screen_btn = self._make_action_btn("GRANT SCREEN 5m", lambda: self._on_grant_perception("screen"))
        self.revoke_screen_btn = self._make_action_btn("REVOKE SCREEN", lambda: self._on_revoke_perception("screen"), variant="paper")
        self.grant_cam_btn = self._make_action_btn("GRANT CAM 5m", lambda: self._on_grant_perception("camera"))
        self.revoke_cam_btn = self._make_action_btn("REVOKE CAM", lambda: self._on_revoke_perception("camera"), variant="paper")
        p_row.addWidget(self.perception_state_label, 1)
        p_row.addWidget(self.grant_screen_btn)
        p_row.addWidget(self.revoke_screen_btn)
        p_row.addWidget(self.grant_cam_btn)
        p_row.addWidget(self.revoke_cam_btn)
        perc_layout.addLayout(p_row)

        app_row = QHBoxLayout()
        self.approval_combo = QComboBox()
        self.approval_combo.setStyleSheet(self._combo_style())
        self.approve_btn = self._make_action_btn("APPROVE SELECTED", lambda: self._on_decide_approval(True))
        self.reject_btn = self._make_action_btn("REJECT SELECTED", lambda: self._on_decide_approval(False), variant="danger")
        app_row.addWidget(self.approval_combo, 1)
        app_row.addWidget(self.approve_btn)
        app_row.addWidget(self.reject_btn)
        perc_layout.addLayout(app_row)
        layout.addWidget(perc_box)

        # Voice Identity & PIN Fallback box
        voice_box = QGroupBox("VOICE IDENTITY & PIN FALLBACK")
        voice_box.setStyleSheet(self._group_style())
        voice_layout = QVBoxLayout(voice_box)
        self.voice_identity_label = QLabel("VOICE PROFILE: NOT ENROLLED")
        self.voice_identity_label.setStyleSheet(
            f"color: {self.PAPER}; font-family: Consolas; font-size: 10px; font-weight: bold;"
        )
        voice_layout.addWidget(self.voice_identity_label)

        v_row = QHBoxLayout()
        self.voice_pin_input = QLineEdit()
        self.voice_pin_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.voice_pin_input.setPlaceholderText("Master PIN fallback...")
        self.voice_pin_input.setStyleSheet(
            f"QLineEdit {{ background: {self.SURFACE}; color: {self.PAPER}; border: 1px solid {self.MUTED}; padding: 4px 8px; font-family: Consolas; font-size: 11px; }}"
        )
        self.unlock_voice_pin_btn = self._make_action_btn("UNLOCK PIN FALLBACK", self._on_unlock_voice_pin)
        self.windows_hello_btn = self._make_action_btn("WINDOWS HELLO", self._on_windows_hello_unlock)
        self.clear_voice_btn = self._make_action_btn("CLEAR VOICE PROFILE", self._on_clear_voice_profile, variant="paper")
        v_row.addWidget(self.voice_pin_input, 1)
        v_row.addWidget(self.unlock_voice_pin_btn)
        v_row.addWidget(self.windows_hello_btn)
        v_row.addWidget(self.clear_voice_btn)
        voice_layout.addLayout(v_row)

        self.os_watchdog_label = QLabel("OS WATCHDOG: checking...")
        self.os_watchdog_label.setStyleSheet(
            f"color: {self.MUTED}; font-family: Consolas; font-size: 10px;"
        )
        voice_layout.addWidget(self.os_watchdog_label)
        layout.addWidget(voice_box)

        self.audit_display = self._make_browser()
        layout.addWidget(self.audit_display, 1)

        return tab

    def _build_evolution_hud_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Evolution Section
        evo_box = QGroupBox("EVOLUTION ENGINE & VERSIONS")
        evo_box.setStyleSheet(self._group_style())
        evo_layout = QVBoxLayout(evo_box)

        self.evolution_status_label = QLabel("EVOLUTION: READY")
        self.evolution_status_label.setStyleSheet(
            f"color: {self.PAPER}; font-family: Consolas; font-size: 11px; font-weight: bold;"
        )
        evo_layout.addWidget(self.evolution_status_label)

        evo_ctrl = QHBoxLayout()
        self.version_combo = QComboBox()
        self.version_combo.setStyleSheet(self._combo_style())
        self.rollback_btn = self._make_action_btn("ROLLBACK VERSION", self._on_rollback_version, variant="warn")
        evo_ctrl.addWidget(self.version_combo, 1)
        evo_ctrl.addWidget(self.rollback_btn)
        evo_layout.addLayout(evo_ctrl)

        self.evolution_display = self._make_browser()
        evo_layout.addWidget(self.evolution_display)
        layout.addWidget(evo_box, 1)

        # Orb Layout / HUD Preferences
        hud_box = QGroupBox("FLOATING ORB HUD PREFERENCES")
        hud_box.setStyleSheet(self._group_style())
        hud_layout = QVBoxLayout(hud_box)

        prefs = self._current_orb_prefs()
        self.orb_pos_label = QLabel(self._format_orb_coords(prefs))
        self.orb_pos_label.setStyleSheet(f"color: {self.PAPER}; font-family: Consolas; font-size: 10px;")
        hud_layout.addWidget(self.orb_pos_label)

        size_row = QHBoxLayout()
        self.size_label = QLabel(f"SIZE: {prefs.size} px")
        self.size_label.setFixedWidth(110)
        self.size_label.setStyleSheet(f"color: {self.PAPER}; font-family: Consolas; font-size: 10px;")
        self.size_slider = QSlider(Qt.Orientation.Horizontal)
        self.size_slider.setRange(MIN_ORB_SIZE, MAX_ORB_SIZE)
        self.size_slider.setValue(prefs.size)
        self.size_slider.valueChanged.connect(self._on_orb_size_changed)
        size_row.addWidget(self.size_label)
        size_row.addWidget(self.size_slider, 1)
        hud_layout.addLayout(size_row)

        op_row = QHBoxLayout()
        self.opacity_label = QLabel(f"OPACITY: {int(prefs.opacity * 100)}%")
        self.opacity_label.setFixedWidth(110)
        self.opacity_label.setStyleSheet(f"color: {self.PAPER}; font-family: Consolas; font-size: 10px;")
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(int(MIN_ORB_OPACITY * 100), int(MAX_ORB_OPACITY * 100))
        self.opacity_slider.setValue(int(prefs.opacity * 100))
        self.opacity_slider.valueChanged.connect(self._on_orb_opacity_changed)
        op_row.addWidget(self.opacity_label)
        op_row.addWidget(self.opacity_slider, 1)
        hud_layout.addLayout(op_row)

        reset_row = QHBoxLayout()
        self.reset_orb_btn = self._make_action_btn("RESET ORB LAYOUT", self._on_reset_orb_layout, variant="paper")
        reset_row.addWidget(self.reset_orb_btn)
        reset_row.addStretch()
        hud_layout.addLayout(reset_row)

        layout.addWidget(hud_box)
        return tab

    # --- Refresh & Snapshot Binding ---

    def refresh_if_visible(self):
        if not self.isVisible():
            return
        if self.action_worker is not None and self.action_worker.isRunning():
            return
        self.refresh_all()

    def refresh_all(self):
        if self.bridge is None or not hasattr(self.bridge, "get_control_center_snapshot"):
            return
        try:
            snap = self.bridge.get_control_center_snapshot()
        except Exception as exc:
            self._set_status(f"Telemetry error: {exc}", error=True)
            return

        self._last_snapshot = snap
        self._render_telemetry(snap.get("telemetry", {}))
        self._render_goals_tab(snap)
        self._render_intelligence_tab(snap.get("intelligence", {}))
        self._render_guardian_tab(snap.get("security", {}), snap.get("telemetry", {}))
        self._render_evolution_hud_tab(snap.get("evolution", {}))

    def _render_telemetry(self, tel: dict[str, Any]):
        app_ver = tel.get("app_version", "?")
        id_ver = tel.get("identity_version", "?")
        runtime_str = "RUNNING" if tel.get("is_running") else "STOPPED"
        uptime = tel.get("uptime", 0.0)
        ticks = tel.get("tick_count", 0)
        cycles = tel.get("cycle_count", 0)
        autonomy = str(tel.get("autonomy_level", "unknown")).upper()
        imode = str(tel.get("interaction_mode", "normal")).upper()
        model = str(tel.get("model_name", "UNKNOWN")).upper()

        self.telemetry_strip.setText(
            f"  VER {app_ver} (ID {id_ver}) | RUNTIME: {runtime_str} ({uptime:.1f}s / {ticks}t / {cycles}c) "
            f"| AUTONOMY: {autonomy} | MODE: {imode} | MODEL: {model}"
        )

        if tel.get("emergency_stop_triggered"):
            self.header_status_label.setText("● EMERGENCY STOP")
        elif tel.get("safe_mode"):
            self.header_status_label.setText("● SAFE MODE")
        elif not tel.get("is_healthy", True):
            self.header_status_label.setText("● DEGRADED")
        else:
            self.header_status_label.setText("● HEALTHY")

    def _render_goals_tab(self, snap: dict[str, Any]):
        tel = snap.get("telemetry", {})
        autonomy = str(tel.get("autonomy_level", "autonomous"))
        safe_mode = bool(tel.get("safe_mode", False))

        idx = self.autonomy_combo.findText(autonomy)
        if idx >= 0:
            self.autonomy_combo.setCurrentIndex(idx)
        self.autonomy_combo.setEnabled(not safe_mode)
        self.apply_autonomy_btn.setEnabled(not safe_mode)

        imode = str(tel.get("interaction_mode", "normal"))
        midx = self.interaction_mode_combo.findText(imode)
        if midx >= 0:
            self.interaction_mode_combo.setCurrentIndex(midx)

        goals = snap.get("goals", [])
        self.goal_select_combo.clear()
        lines: list[str] = []
        for g in goals:
            gid = g.get("goal_id", "")
            status = str(g.get("status", "pending")).upper()
            pct = int(float(g.get("progress", 0.0)) * 100)
            title = escape(str(g.get("title", "")))
            lines.append(
                f'<p><b style="color:{self.ACCENT};">[{status} {pct}% | P{g.get("priority", 5)}]</b> '
                f'{title} <span style="color:{self.MUTED};">({escape(gid[:8])})</span></p>'
            )
            if status in {"PENDING", "RUNNING"}:
                self.goal_select_combo.addItem(f"{g.get('title', '')[:45]} ({gid[:8]})", gid)
            plan = g.get("plan")
            if plan and plan.get("steps"):
                for i, step in enumerate(plan["steps"], 1):
                    st = str(step.get("status", "pending")).upper()
                    desc = escape(str(step.get("description", "")))
                    lines.append(f'<div style="margin-left:16px; color:{self.PAPER};">  {i}. [{st}] {desc}</div>')

        feedback = snap.get("last_action_feedback")
        if feedback:
            lines.append(
                f'<hr/><p style="color:{self.MUTED};"><b>LAST LOOP FEEDBACK:</b> '
                f'success={feedback.get("success")} | status={escape(str(feedback.get("plan_status")))} | '
                f'steps={feedback.get("completed_steps")}</p>'
            )

        self.cancel_goal_btn.setEnabled(self.goal_select_combo.count() > 0)
        self.goals_display.setHtml("".join(lines) if lines else "<p>No goals recorded in current runtime.</p>")

        suggestions = snap.get("pending_suggestions", [])
        self.suggestion_combo.clear()
        sug_lines = []
        for s in suggestions:
            sid = s.get("suggestion_id", "")
            prompt = s.get("prompt_text", "")
            self.suggestion_combo.addItem(f"{prompt[:50]} ({sid[:8]})", sid)
            sug_lines.append(
                f'<p><b>[{escape(str(s.get("risk_level", "safe")).upper())}]</b> {escape(prompt)}</p>'
            )
        has_sug = self.suggestion_combo.count() > 0
        self.accept_sug_btn.setEnabled(has_sug)
        self.dismiss_sug_btn.setEnabled(has_sug)
        self.suggestions_display.setHtml(
            "".join(sug_lines) if sug_lines else "<p>No pending proactive suggestions.</p>"
        )

    def _render_intelligence_tab(self, intel: dict[str, Any]):
        conv = intel.get("conversation", {})
        tavily = intel.get("tavily")
        tavily_str = (
            f"{tavily['remaining']}/{tavily['limit']} rem ({tavily['month']})"
            if tavily
            else "tracker unavailable"
        )
        self.intel_summary_label.setText(
            f"TOPIC: {conv.get('topic') or 'none'} | FOCUS: {conv.get('focus') or 'none'} "
            f"| MSGS: {conv.get('message_count', 0)} | TAVILY: {tavily_str}"
        )

        # Preserve manual search results if user typed a filter query; otherwise show recent
        if not self.memory_search_input.text().strip():
            self._render_memory_list(intel.get("memories", []))

        workflows = intel.get("workflows", [])
        current_wf = self.workflow_combo.currentData()
        self.workflow_combo.clear()
        for wf in workflows:
            self.workflow_combo.addItem(
                f"{wf.get('title', '')} ({wf.get('steps_count', 0)} steps)",
                wf.get("workflow_id") or wf.get("title"),
            )
        if current_wf:
            idx = self.workflow_combo.findData(current_wf)
            if idx >= 0:
                self.workflow_combo.setCurrentIndex(idx)
        self.run_workflow_btn.setEnabled(self.workflow_combo.count() > 0)

        topics = intel.get("knowledge_topics", [])
        exps = intel.get("experiences", [])
        html_parts = [
            f'<p><b style="color:{self.ACCENT};">KNOWLEDGE TOPICS ({len(topics)}):</b> '
            f'{escape(", ".join(topics[:20])) if topics else "none"}</p>',
            f'<p><b style="color:{self.ACCENT};">WORKFLOWS ({len(workflows)}):</b> '
            f'{escape(", ".join(w.get("title", "") for w in workflows[:10])) if workflows else "none"}</p>',
            f'<p><b style="color:{self.ACCENT};">EXPERIENCE JOURNAL ({len(exps)}):</b></p>',
        ]
        for e in exps:
            html_parts.append(
                f'<div>- [{escape(str(e.get("outcome", "")).upper())}] '
                f'{escape(str(e.get("title", "")))} — {escape(str(e.get("reflection_notes", "")))}</div>'
            )
        self.knowledge_exp_display.setHtml("".join(html_parts))

    def _render_memory_list(self, memories: list[dict[str, Any]]):
        if not memories:
            self.memories_display.setHtml("<p>No memories matched.</p>")
            return
        parts = []
        for m in memories:
            mtype = str(m.get("memory_type", "general")).upper()
            imp = float(m.get("importance", 0.5))
            content = escape(str(m.get("content", "")))
            parts.append(f'<p><b style="color:{self.ACCENT};">[{mtype} | {imp:.2f}]</b> {content}</p>')
        self.memories_display.setHtml("".join(parts))

    def _render_guardian_tab(self, sec: dict[str, Any], tel: dict[str, Any]):
        dash = sec.get("dashboard", {})
        health = dash.get("health", {})
        integrity = dash.get("integrity", {})
        vault = dash.get("vault", {})

        safe_mode = bool(health.get("safe_mode", tel.get("safe_mode", False)))
        estop = bool(health.get("emergency_stop_triggered", tel.get("emergency_stop_triggered", False)))
        hb = tel.get("seconds_since_heartbeat")
        hb_str = f"{hb:.1f}s" if isinstance(hb, (int, float)) else "n/a"

        self.guardian_summary_label.setText(
            f"HEALTHY: {health.get('is_healthy', tel.get('is_healthy', True))} | HB AGO: {hb_str} "
            f"| INTEGRITY: {integrity.get('healthy', 'n/a')} | SAFE MODE: {safe_mode} | E-STOP: {estop} "
            f"| VAULT LOCKED: {vault.get('locked', True)}"
        )

        self.safe_mode_btn.setText("EXIT SAFE MODE" if safe_mode else "ENABLE SAFE MODE")

        perc = sec.get("perception", {})
        scr = perc.get("screen", {})
        cam = perc.get("camera", {})
        vis = perc.get("vision", {})
        scr_txt = f"ON ({int(scr.get('remaining_seconds', 0))}s)" if scr.get("active") else "OFF"
        cam_txt = f"ON ({int(cam.get('remaining_seconds', 0))}s)" if cam.get("active") else "OFF"
        vis_txt = (
            f"{vis.get('model_name', 'VLM')} ({vis.get('provider', 'local')})"
            if vis.get("available")
            else "OCR FALLBACK"
        )
        self.perception_state_label.setText(
            f"SCREEN: {scr_txt} | CAMERA: {cam_txt} | VLM: {vis_txt}"
        )

        approvals = sec.get("pending_approvals", [])
        self.approval_combo.clear()
        for req in approvals:
            rid = req.get("request_id", "")
            self.approval_combo.addItem(
                f"{req.get('tool_name', '')} — {req.get('reason', '')[:40]} ({rid[:8]})",
                rid,
            )
        has_app = self.approval_combo.count() > 0
        self.approve_btn.setEnabled(has_app)
        self.reject_btn.setEnabled(has_app)

        vi = sec.get("voice_identity", {})
        if vi:
            enrolled = bool(vi.get("enrolled", False))
            speaker = vi.get("speaker_name") or "none"
            conf = float(vi.get("last_confidence", 0.0))
            pin_ok = bool(vi.get("pin_session_authenticated", False))
            locked = bool(vi.get("locked_out", False))
            status_parts = [
                f"ENROLLED: {'YES (' + str(speaker) + ')' if enrolled else 'NO'}",
                f"LAST SCORE: {conf:.2f}",
                f"PIN SESSION: {'ACTIVE' if pin_ok else 'OFF'}",
            ]
            if locked:
                status_parts.append(f"LOCKED ({vi.get('remaining_lockout_seconds', 0)}s)")
            self.voice_identity_label.setText(" | ".join(status_parts))
            self.clear_voice_btn.setEnabled(enrolled)
        else:
            self.voice_identity_label.setText("VOICE PROFILE: UNAVAILABLE")
            self.clear_voice_btn.setEnabled(False)

        wd = sec.get("os_watchdog", {})
        if isinstance(wd, dict) and wd.get("task_name"):
            self.os_watchdog_label.setText(
                f"OS WATCHDOG: {wd.get('task_name')} | CMD: {wd.get('supervisor_command', '')}"
            )
        else:
            self.os_watchdog_label.setText("OS WATCHDOG: UNAVAILABLE")

        audits = sec.get("audits", [])
        if not audits:
            self.audit_display.setHtml("<p>No recent audit events logged.</p>")
        else:
            audit_html = []
            for rec in audits[-25:]:
                data = rec.get("data") if isinstance(rec.get("data"), dict) else {}
                ev = escape(str(rec.get("event_type", rec.get("event", ""))))
                tool = escape(str(rec.get("tool_name") or data.get("tool_name") or rec.get("component") or ""))
                if "success" in data and data.get("success") is not None:
                    status_val = "OK" if data["success"] else f"FAIL ({data.get('error') or ''})".strip()
                else:
                    status_val = rec.get("status") or rec.get("decision") or rec.get("risk_level") or ""
                status = escape(str(status_val))
                audit_html.append(f'<div>[{ev}] <b>{tool}</b> {status}</div>')
            self.audit_display.setHtml("".join(audit_html))

    def _render_evolution_hud_tab(self, evo: dict[str, Any]):
        blocked = bool(evo.get("blocked", False))
        reason = str(evo.get("block_reason", ""))
        self.evolution_status_label.setText(
            f"EVOLUTION: BLOCKED ({reason})" if blocked else "EVOLUTION: READY (Sandboxed)"
        )

        versions = evo.get("versions", [])
        journal = evo.get("journal", [])

        self.version_combo.clear()
        parts = []
        for v in versions:
            ver = str(v.get("version", ""))
            st = str(v.get("status", ""))
            cap = str(v.get("capability_name", ""))
            rolled = bool(v.get("rolled_back", False))
            if not rolled and st == "deployed":
                self.version_combo.addItem(f"v{ver} — {cap}", ver)
            parts.append(
                f'<p><b style="color:{self.ACCENT};">[v{escape(ver)} | {escape(st.upper())}]</b> '
                f'{escape(cap)} — {escape(str(v.get("reason", "")))}</p>'
            )
        if journal:
            parts.append(f'<hr/><p><b>EVOLUTION JOURNAL ({len(journal)}):</b></p>')
            for j in journal[-10:]:
                parts.append(
                    f'<div>- {escape(str(j.get("experiment_id", "")))}: {escape(str(j.get("goal", "")))} '
                    f'(deployed={j.get("deployed")}, rolled_back={j.get("rolled_back")})</div>'
                )

        self.rollback_btn.setEnabled((not blocked) and self.version_combo.count() > 0)
        self.evolution_display.setHtml(
            "".join(parts) if parts else "<p>No evolution versions or experiments recorded yet.</p>"
        )

        # Sync orb HUD readout cleanly without triggering recursive saves
        prefs = self._current_orb_prefs()
        self.orb_pos_label.setText(self._format_orb_coords(prefs))

    # --- Actions & Workers ---

    def _run_async(self, action_name: str, fn, *args, **kwargs):
        if self.action_worker is not None and self.action_worker.isRunning():
            self._set_status("Another control operation is already running.", error=True)
            return
        self._set_status(f"Executing {action_name}...")
        self.action_worker = ControlActionWorker(action_name, fn, *args, **kwargs)
        self.action_worker.finished_action.connect(self._on_action_finished)
        self.action_worker.start()

    def _on_action_finished(self, action_name: str, result: dict[str, Any]):
        if self.action_worker is not None:
            self.action_worker.wait()
            self.action_worker = None
        ok = bool(result.get("success", False))
        if result.get("waiting_for_approval"):
            msg = f"Approval requested ({result.get('approval_request_id', '')[:8]}). Review pending approvals."
            self._set_status(msg, error=False)
        elif ok:
            self._set_status(result.get("message") or f"{action_name} completed.", error=False)
        else:
            self._set_status(result.get("error") or f"{action_name} failed.", error=True)
        self.refresh_all()

    def _set_status(self, message: str, error: bool = False):
        color = self.DANGER if error else self.ACCENT
        self.action_status_label.setStyleSheet(
            f"""
            background: {self.BG};
            color: {color};
            border: none;
            border-top: 2px solid {self.BORDER};
            font-family: Consolas;
            font-size: 10px;
            padding: 0 12px;
            """
        )
        self.action_status_label.setText(message)

    def _confirm_action(self, title: str, text: str) -> bool:
        reply = QMessageBox.question(
            self,
            title,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _on_set_autonomy(self):
        level = self.autonomy_combo.currentText()
        self._run_async("set_autonomy", self.bridge.set_autonomy_level, level)

    def _on_set_interaction_mode(self):
        mode = self.interaction_mode_combo.currentText()
        self._run_async("set_interaction_mode", self.bridge.set_interaction_mode, mode)

    def _on_cancel_goal(self):
        gid = self.goal_select_combo.currentData()
        if gid:
            self._run_async("cancel_goal", self.bridge.cancel_goal, gid)

    def _on_accept_suggestion(self):
        sid = self.suggestion_combo.currentData()
        if sid:
            self._run_async("accept_suggestion", self.bridge.accept_suggestion, sid)

    def _on_dismiss_suggestion(self):
        sid = self.suggestion_combo.currentData()
        if sid:
            self._run_async("dismiss_suggestion", self.bridge.dismiss_suggestion, sid)

    def _on_search_memories(self):
        query = self.memory_search_input.text().strip()
        results = self.bridge.search_memories(query, limit=25)
        self._render_memory_list(results)
        self._set_status(f"Found {len(results)} memory record(s).")

    def _on_run_workflow(self):
        wf_id = self.workflow_combo.currentData()
        if wf_id:
            self._run_async("run_workflow", self.bridge.run_workflow, wf_id)

    def _on_toggle_safe_mode(self):
        tel = self._last_snapshot.get("telemetry", {})
        currently_safe = bool(tel.get("safe_mode", False))
        self._run_async("toggle_safe_mode", self.bridge.toggle_safe_mode, not currently_safe)

    def _on_emergency_stop(self):
        if self._confirm_action(
            "Confirm Emergency Stop",
            "Immediately halt NiraRuntime, cancel pending approvals, and lock tool execution?",
        ):
            self._run_async("emergency_stop", self.bridge.trigger_emergency_stop)

    def _on_backup_db(self):
        self._run_async("database_backup", self.bridge.trigger_database_backup)

    def _on_grant_perception(self, modality: str):
        self._run_async(f"grant_{modality}", self.bridge.request_perception_access, modality, 300)

    def _on_revoke_perception(self, modality: str):
        self._run_async(f"revoke_{modality}", self.bridge.revoke_perception_access, modality)

    def _on_decide_approval(self, approved: bool):
        rid = self.approval_combo.currentData()
        if not rid:
            return
        fn = self.bridge.approve_action if approved else self.bridge.reject_action
        self._run_async("approval_decision", fn, rid)

    def _on_unlock_voice_pin(self):
        pin = self.voice_pin_input.text().strip()
        if not pin:
            self._set_status("Enter master PIN to unlock voice fallback.", error=True)
            return
        self.voice_pin_input.clear()
        self._run_async("unlock_voice_pin", self.bridge.unlock_voice_pin_fallback, pin)

    def _on_windows_hello_unlock(self):
        self._run_async("windows_hello_unlock", self.bridge.authenticate_windows_hello)

    def _on_clear_voice_profile(self):
        if self._confirm_action(
            "Confirm Clear Voice Profile",
            "Delete the enrolled speaker voiceprint profile?",
        ):
            self._run_async("clear_voice_profile", self.bridge.clear_speaker_voice)

    def _on_rollback_version(self):
        ver = self.version_combo.currentData()
        if not ver:
            return
        if self._confirm_action(
            "Confirm Evolution Rollback",
            f"Roll back deployed evolution version v{ver}?",
        ):
            self._run_async("rollback_evolution", self.bridge.rollback_evolution_version, ver)

    # --- Orb Layout / Preferences Controls ---

    def _current_orb_prefs(self) -> OrbPreferences:
        if self.orb is not None and hasattr(self.orb, "prefs"):
            return self.orb.prefs
        return self.preferences_store.load()

    @staticmethod
    def _format_orb_coords(prefs: OrbPreferences) -> str:
        x_str = str(prefs.x) if prefs.x is not None else "auto"
        y_str = str(prefs.y) if prefs.y is not None else "auto"
        return f"POSITION: ({x_str}, {y_str}) | SIZE: {prefs.size} px | OPACITY: {int(prefs.opacity * 100)}%"

    def _on_orb_size_changed(self, value: int):
        self.size_label.setText(f"SIZE: {value} px")
        if self.orb is not None and hasattr(self.orb, "set_orb_size"):
            self.orb.set_orb_size(value, persist=True)
            prefs = self.orb.prefs
        else:
            prefs = self._current_orb_prefs()
            prefs.size = value
            prefs = self.preferences_store.save(prefs)
        self.orb_pos_label.setText(self._format_orb_coords(prefs))

    def _on_orb_opacity_changed(self, value: int):
        opacity = value / 100.0
        self.opacity_label.setText(f"OPACITY: {value}%")
        if self.orb is not None and hasattr(self.orb, "set_opacity"):
            self.orb.set_opacity(opacity, persist=True)
            prefs = self.orb.prefs
        else:
            prefs = self._current_orb_prefs()
            prefs.opacity = opacity
            prefs = self.preferences_store.save(prefs)
        self.orb_pos_label.setText(self._format_orb_coords(prefs))

    def _on_reset_orb_layout(self):
        if self.orb is not None and hasattr(self.orb, "reset_preferences"):
            prefs = self.orb.reset_preferences()
        else:
            prefs = self.preferences_store.reset()
        self.size_slider.blockSignals(True)
        self.opacity_slider.blockSignals(True)
        self.size_slider.setValue(prefs.size)
        self.opacity_slider.setValue(int(prefs.opacity * 100))
        self.size_slider.blockSignals(False)
        self.opacity_slider.blockSignals(False)
        self.size_label.setText(f"SIZE: {prefs.size} px")
        self.opacity_label.setText(f"OPACITY: {int(prefs.opacity * 100)}%")
        self.orb_pos_label.setText(self._format_orb_coords(prefs))
        self._set_status("Orb layout preferences reset to defaults.")

    # --- Window Movement & Lifecycle ---

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            cur = event.globalPosition().toPoint()
            if not cur.isNull():
                delta = cur - self.old_pos
                self.move(self.pos() + delta)
                self.old_pos = cur

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event):
        self.refresh_timer.stop()
        if self.action_worker is not None and self.action_worker.isRunning():
            self.action_worker.wait(3000)
        event.accept()

