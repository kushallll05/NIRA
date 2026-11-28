import math
from PyQt6.QtWidgets import QApplication, QMenu, QWidget
from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt6.QtGui import QAction, QColor, QPainter, QPen, QRadialGradient

from ui.chat_window import NiraChatWindow
from ui.preferences import DEFAULT_ORB_SIZE, OrbPreferences, UIPreferencesStore


class NiraFloatingOrb(QWidget):
    def __init__(self, bridge=None, preferences: UIPreferencesStore | None = None):
        super().__init__()
        self.bridge = bridge
        self.chat_window = None
        self.control_center = None
        self.preferences_store = preferences or UIPreferencesStore()
        self.prefs = self.preferences_store.load()

        self.anim_phase = 0.0
        self._state_override = None
        self._voice_amplitude = 0.0
        self._display_amplitude = 0.0
        self._drag_moved = False
        self.old_pos = QPoint()

        self.init_ui()

        # Smooth ~33fps ambient/reactive animation timer
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self.update_animation)
        self.anim_timer.start(30)

    def set_state(self, state: str):
        """Set orb visual state (used standalone or as an override)."""
        self._state_override = state
        if self.bridge is not None:
            self.bridge.current_state = state

    def set_opacity(self, opacity: float, persist: bool = False):
        """Adjust orb window opacity (0.2 to 1.0)."""
        self.prefs.opacity = max(0.2, min(1.0, float(opacity)))
        self.setWindowOpacity(self.prefs.opacity)
        if persist:
            self._save_preferences()

    def set_orb_size(self, size: int, persist: bool = False):
        """Adjust orb footprint (56 to 140 px) while keeping position clamped to screen."""
        clamped = OrbPreferences(size=size).size
        self.prefs.size = clamped
        self.resize(clamped, clamped)
        self._clamp_to_screen()
        self.update()
        if persist:
            self._save_preferences()

    def set_voice_amplitude(self, amplitude: float):
        """Modulate orb aura radius from active speech amplitude (0.0 to 1.0)."""
        self._voice_amplitude = max(0.0, min(1.0, float(amplitude)))
        if self._voice_amplitude == 0.0 and self._display_amplitude < 0.02:
            self._display_amplitude = 0.0

    def _current_screen_geometry(self):
        screen = self.screen()
        if screen is None:
            app = QApplication.instance()
            screen = app.primaryScreen() if app is not None else None
        if screen is not None:
            return screen.availableGeometry()
        return None

    def _default_position(self, size: int) -> tuple[int, int]:
        geom = self._current_screen_geometry()
        if geom is None:
            return 100, 100
        return (
            geom.right() - size - 40,
            geom.bottom() - size - 70,
        )

    def _clamp_to_screen(self) -> None:
        geom = self._current_screen_geometry()
        if geom is None:
            return
        max_x = max(geom.left(), geom.right() - self.width() + 1)
        max_y = max(geom.top(), geom.bottom() - self.height() + 1)
        clamped_x = max(geom.left(), min(max_x, self.x()))
        clamped_y = max(geom.top(), min(max_y, self.y()))
        if clamped_x != self.x() or clamped_y != self.y():
            self.move(clamped_x, clamped_y)

    def _save_preferences(self) -> None:
        self.prefs.x = self.x()
        self.prefs.y = self.y()
        self.prefs = self.preferences_store.save(self.prefs)

    def apply_preferences(self, prefs: OrbPreferences, persist: bool = False) -> None:
        """Apply position, size, and opacity preferences safely within the visible screen."""
        self.prefs = OrbPreferences(
            x=prefs.x,
            y=prefs.y,
            size=prefs.size,
            opacity=prefs.opacity,
        )
        self.resize(self.prefs.size, self.prefs.size)
        self.setWindowOpacity(self.prefs.opacity)
        if self.prefs.x is not None and self.prefs.y is not None:
            self.move(self.prefs.x, self.prefs.y)
        else:
            def_x, def_y = self._default_position(self.prefs.size)
            self.move(def_x, def_y)
        self._clamp_to_screen()
        self.update()
        if persist:
            self._save_preferences()

    def reset_preferences(self) -> OrbPreferences:
        """Reset orb position, size, and opacity to defaults and persist."""
        self.prefs = self.preferences_store.reset()
        self.apply_preferences(self.prefs, persist=False)
        return self.prefs

    def init_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.SubWindow
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

        self.apply_preferences(self.prefs, persist=False)
        self.old_pos = QPoint()
        self.setMouseTracking(True)

    def _effective_state(self) -> str:
        return (
            self._state_override
            if self._state_override is not None
            else getattr(self.bridge, "current_state", "idle")
        )

    def update_animation(self):
        try:
            if not self.isVisible():
                return
            state = self._effective_state()
            speed = 0.04
            if state in {"thinking", "working"}:
                speed = 0.075
            elif state == "speaking":
                speed = 0.06 + (self._voice_amplitude * 0.05)

            self.anim_phase += speed
            if self.anim_phase > 2 * math.pi:
                self.anim_phase -= 2 * math.pi

            self._display_amplitude += (self._voice_amplitude - self._display_amplitude) * 0.35
            if self._voice_amplitude == 0.0 and self._display_amplitude < 0.01:
                self._display_amplitude = 0.0

            self.update()
        except (RuntimeError, AttributeError):
            if hasattr(self, "anim_timer") and self.anim_timer is not None:
                self.anim_timer.stop()

    def paintEvent(self, event):
        try:
            painter = QPainter(self)
        except RuntimeError:
            return
        if not painter.isActive():
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        scale = min(self.width(), self.height()) / float(DEFAULT_ORB_SIZE)
        painter.save()
        painter.scale(scale, scale)

        state = self._effective_state()
        safe_mode = bool(
            getattr(getattr(getattr(self.bridge, "core", None), "guardian", None), "safe_mode", False)
        )

        center_x, center_y = 40.0, 40.0
        effective_amp = max(self._voice_amplitude, self._display_amplitude)
        base_radius = 20.5 if state == "idle" else 23.0
        amp_boost = effective_amp * 5.2 if state == "speaking" else effective_amp * 2.0
        pulse = math.sin(self.anim_phase) * 1.4 + amp_boost
        current_radius = base_radius + pulse

        state_colors = {
            "idle": QColor(0, 191, 255, 80),
            "listening": QColor(0, 229, 255, 160),
            "thinking": QColor(255, 165, 0, 155),
            "speaking": QColor(0, 255, 127, 165),
            "working": QColor(198, 255, 0, 160),
            "locked": QColor(255, 110, 64, 160),
            "error": QColor(255, 68, 68, 175),
        }
        glow_color = state_colors.get(state, QColor(0, 191, 255, 130))

        # 1. Layered 3D depth ambient shadow & holographic volumetric glow
        shadow_grad = QRadialGradient(center_x + 2.0, center_y + 4.0, current_radius * 1.55)
        shadow_grad.setColorAt(0.0, QColor(0, 0, 0, 90))
        shadow_grad.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(shadow_grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(
            QRectF(
                center_x - current_radius * 1.45,
                center_y - current_radius * 1.35,
                current_radius * 2.9,
                current_radius * 2.9,
            )
        )

        gradient = QRadialGradient(center_x, center_y, current_radius * 1.9)
        gradient.setColorAt(0.0, glow_color)
        gradient.setColorAt(0.5, QColor(8, 127, 181, 60))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
        painter.setBrush(gradient)
        painter.drawEllipse(
            QRectF(
                center_x - current_radius * 1.9,
                center_y - current_radius * 1.9,
                current_radius * 3.8,
                current_radius * 3.8,
            )
        )

        # Acoustic wave halo when actively speaking with non-zero amplitude
        if state == "speaking" and effective_amp > 0.02:
            wave_r = current_radius + 7.5 + (effective_amp * 6.5)
            wave_alpha = min(210, int(70 + effective_amp * 140))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(0, 255, 127, wave_alpha), 1.4))
            painter.drawEllipse(QRectF(center_x - wave_r, center_y - wave_r, wave_r * 2, wave_r * 2))

        # 2. Dimensional 3D Reactor Core Sphere (offset light source + rim depth)
        core_gradient = QRadialGradient(center_x - 5.5, center_y - 5.5, current_radius * 1.15)
        core_gradient.setColorAt(0.0, QColor(220, 250, 255, 250))
        core_gradient.setColorAt(0.28, QColor(125, 226, 255, 235))
        core_gradient.setColorAt(0.65, QColor(8, 127, 181, 240))
        core_gradient.setColorAt(0.92, QColor(4, 48, 76, 250))
        core_gradient.setColorAt(1.0, QColor(2, 22, 38, 255))

        painter.setBrush(core_gradient)
        rim_color = QColor(198, 255, 0, 210) if state == "working" else QColor(167, 240, 255, 210)
        painter.setPen(QPen(rim_color, 1.25))
        painter.drawEllipse(
            QRectF(center_x - current_radius, center_y - current_radius, current_radius * 2, current_radius * 2)
        )

        # Top-left spherical specular highlight
        spec_r = current_radius * 0.42
        spec_grad = QRadialGradient(center_x - current_radius * 0.35, center_y - current_radius * 0.38, spec_r)
        spec_grad.setColorAt(0.0, QColor(255, 255, 255, 150))
        spec_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(spec_grad)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(
            QRectF(
                center_x - current_radius * 0.65,
                center_y - current_radius * 0.68,
                spec_r * 1.6,
                spec_r * 1.35,
            )
        )

        # 3. Concentric Counter-Rotating Orbital HUD Rings & Micro-Particles
        painter.setBrush(Qt.BrushStyle.NoBrush)
        ring_pen_1 = QPen(QColor(167, 240, 255, 145), 0.9, Qt.PenStyle.DashLine)
        painter.setPen(ring_pen_1)
        r1 = current_radius + 4.5 + (math.cos(self.anim_phase * 1.5) * 1.0)
        painter.drawEllipse(QRectF(center_x - r1, center_y - r1, r1 * 2, r1 * 2))

        ring_pen_2 = QPen(QColor(0, 191, 255, 190), 1.1)
        painter.setPen(ring_pen_2)
        r2 = current_radius + 8.5
        start_angle = int(self.anim_phase * 57.2958) % 360
        painter.drawArc(QRectF(center_x - r2, center_y - r2, r2 * 2, r2 * 2), start_angle * 16, 95 * 16)
        painter.drawArc(
            QRectF(center_x - r2, center_y - r2, r2 * 2, r2 * 2),
            ((start_angle + 180) % 360) * 16,
            65 * 16,
        )

        if safe_mode:
            safe_pen = QPen(QColor(255, 159, 28, 220), 1.3, Qt.PenStyle.DotLine)
            painter.setPen(safe_pen)
            r_safe = current_radius + 11.0
            painter.drawEllipse(QRectF(center_x - r_safe, center_y - r_safe, r_safe * 2, r_safe * 2))

        # Orbiting depth nodes
        painter.setPen(Qt.PenStyle.NoPen)
        for idx in range(4):
            angle = self.anim_phase * (1.2 if idx % 2 == 0 else -0.9) + (idx * math.pi / 2.0)
            orbit_r = r2 + (idx % 2) * 1.8
            px = center_x + math.cos(angle) * orbit_r
            py = center_y + math.sin(angle) * orbit_r
            node_alpha = 190 if idx % 2 == 0 else 130
            painter.setBrush(QColor(167, 240, 255, node_alpha))
            painter.drawEllipse(QRectF(px - 1.3, py - 1.3, 2.6, 2.6))

        # 4. Visible Screen / Camera Active Indicator LED
        screen_on, camera_on = self._get_perception_flags()
        if screen_on or camera_on:
            led_color = QColor(255, 59, 48, 240) if camera_on else QColor(255, 159, 28, 240)
            painter.setBrush(led_color)
            painter.setPen(QPen(QColor(255, 255, 255, 220), 1.0))
            painter.drawEllipse(QRectF(center_x + 17.0, center_y - 25.0, 8.0, 8.0))

        painter.restore()

    def _get_perception_flags(self) -> tuple[bool, bool]:
        core = getattr(self.bridge, "core", None)
        if core is None or not hasattr(core, "perception_status"):
            return False, False
        try:
            st = core.perception_status()
            return bool(st.get("screen", {}).get("active")), bool(st.get("camera", {}).get("active"))
        except Exception:
            return False, False

    def enterEvent(self, event):
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        state = self._effective_state()
        safe_mode = bool(
            getattr(getattr(getattr(self.bridge, "core", None), "guardian", None), "safe_mode", False)
        )
        screen_on, camera_on = self._get_perception_flags()
        tags = []
        if safe_mode:
            tags.append("SAFE MODE")
        if screen_on:
            tags.append("SCREEN ON")
        if camera_on:
            tags.append("CAM ON")
        mode_tag = f" [{', '.join(tags)}]" if tags else ""
        self.setToolTip(
            f"NIRA ({state.upper()}){mode_tag} — Click to open console, right-click for menu"
        )
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.old_pos = event.globalPosition().toPoint()
            self._drag_moved = False
        elif event.button() == Qt.MouseButton.RightButton:
            self.show_context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            current_global = event.globalPosition().toPoint()
            if not current_global.isNull():
                delta = current_global - self.old_pos
                if delta.manhattanLength() >= 2:
                    self._drag_moved = True
                    self.move(self.x() + delta.x(), self.y() + delta.y())
                    self.old_pos = current_global

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if self._drag_moved:
                self._clamp_to_screen()
                self._save_preferences()
            else:
                self.toggle_chat_window()
            self._drag_moved = False

    def show_context_menu(self, global_pos):
        menu = QMenu(self)
        menu.setStyleSheet("""
            QMenu {
                background-color: #030A12;
                color: #A7F0FF;
                border: 1px solid #00BFFF;
                font-family: Consolas;
                font-size: 12px;
                padding: 4px;
            }
            QMenu::item {
                padding: 6px 20px;
            }
            QMenu::item:selected {
                background-color: #087FB5;
                color: #ffffff;
            }
        """)

        toggle_action = QAction("Open NIRA Console", self)
        toggle_action.triggered.connect(self.toggle_chat_window)
        menu.addAction(toggle_action)

        control_action = QAction("Open Control Center", self)
        control_action.triggered.connect(self.open_control_center)
        menu.addAction(control_action)

        reset_pos_action = QAction("Reset Orb Layout", self)
        reset_pos_action.triggered.connect(self.reset_preferences)
        menu.addAction(reset_pos_action)

        menu.addSeparator()

        quit_action = QAction("Terminate NIRA", self)
        quit_action.triggered.connect(self.close_application)
        menu.addAction(quit_action)

        menu.exec(global_pos)

    def _ensure_chat_window(self) -> NiraChatWindow:
        if self.chat_window is None or not self.chat_window.isVisible():
            self.chat_window = NiraChatWindow(self.bridge)
            if hasattr(self.chat_window, "voice_amplitude_changed"):
                self.chat_window.voice_amplitude_changed.connect(self.set_voice_amplitude)
            if hasattr(self.chat_window, "open_control_center_requested"):
                self.chat_window.open_control_center_requested.connect(self.open_control_center)
        return self.chat_window

    def toggle_chat_window(self):
        if self.bridge is None:
            return
        chat = self._ensure_chat_window()
        if not chat.isVisible():
            chat.show()
        chat.raise_()
        chat.activateWindow()
        chat.input_field.setFocus()

    def open_control_center(self):
        if self.bridge is None:
            return
        from ui.control_center import NiraControlCenterWindow

        if self.control_center is None:
            self.control_center = NiraControlCenterWindow(
                bridge=self.bridge,
                orb=self,
                preferences_store=self.preferences_store,
            )
        self.control_center.refresh_all()
        self.control_center.show()
        self.control_center.raise_()
        self.control_center.activateWindow()

    def closeEvent(self, event):
        if hasattr(self, "anim_timer") and self.anim_timer is not None:
            self.anim_timer.stop()
        if self.chat_window is not None and self.chat_window.isVisible():
            self.chat_window.close()
            if self.chat_window.isVisible():
                event.ignore()
                return
        if self.control_center is not None and self.control_center.isVisible():
            self.control_center.close()
        event.accept()

    def close_application(self):
        if self.chat_window is not None and self.chat_window.isVisible():
            self.chat_window.close()
            if self.chat_window.isVisible():
                return
        if self.control_center is not None and self.control_center.isVisible():
            self.control_center.close()
        if hasattr(self, "anim_timer") and self.anim_timer is not None:
            self.anim_timer.stop()
        self.close()
        app = QApplication.instance()
        if app is not None:
            app.quit()
