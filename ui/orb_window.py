import math
from PyQt6.QtWidgets import QWidget, QMenu
from PyQt6.QtCore import Qt, QPoint, QTimer, QRectF
from PyQt6.QtGui import QPainter, QColor, QRadialGradient, QPen, QAction
from ui.chat_window import NiraChatWindow

class NiraFloatingOrb(QWidget):
    def __init__(self, bridge=None):
        super().__init__()
        self.bridge = bridge
        self.chat_window = None

        self.anim_phase = 0.0
        self._state_override = None
        self._voice_amplitude = 0.0
        self.init_ui()

        # Smooth 60fps-style animation timer
        self.anim_timer = QTimer(self)
        self.anim_timer.timeout.connect(self.update_animation)
        self.anim_timer.start(30)

    def set_state(self, state: str):
        """Set orb visual state (used standalone or as an override)."""
        self._state_override = state
        if self.bridge is not None:
            self.bridge.current_state = state

    def set_opacity(self, opacity: float):
        """Adjust orb window opacity (0.1 to 1.0)."""
        self.setWindowOpacity(max(0.1, min(1.0, float(opacity))))

    def set_voice_amplitude(self, amplitude: float):
        """Modulate orb aura radius from active speech amplitude (0.0 to 1.0)."""
        self._voice_amplitude = max(0.0, min(1.0, float(amplitude)))

    def init_ui(self):
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.SubWindow
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        
        # Compact ambient footprint
        self.resize(80, 80)
        
        screen = self.screen().geometry()
        self.move(screen.width() - 130, screen.height() - 160)

        self.old_pos = QPoint()
        self.setMouseTracking(True)

    def update_animation(self):
        try:
            if not self.isVisible():
                return
            self.anim_phase += 0.04
            if self.anim_phase > 2 * math.pi:
                self.anim_phase = 0.0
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

        state = (
            self._state_override
            if self._state_override is not None
            else getattr(self.bridge, "current_state", "idle")
        )

        center_x, center_y = 40.0, 40.0
        base_radius = 21.0 if state == "idle" else 24.5
        amp_boost = self._voice_amplitude * 4.0 if state == "speaking" else 0.0
        pulse = math.sin(self.anim_phase) * 1.5 + amp_boost
        current_radius = base_radius + pulse

        # 1. Outer Holographic Glow Aura
        state_colors = {
            "idle": QColor(0, 191, 255, 70),
            "listening": QColor(0, 229, 255, 145),
            "thinking": QColor(255, 165, 0, 140),
            "speaking": QColor(0, 255, 127, 145),
            "working": QColor(198, 255, 0, 145),
            "locked": QColor(255, 110, 64, 150),
            "error": QColor(255, 68, 68, 160),
        }
        glow_color = state_colors.get(state, QColor(0, 191, 255, 130))

        gradient = QRadialGradient(center_x, center_y, current_radius * 2.0)
        gradient.setColorAt(0.0, glow_color)
        gradient.setColorAt(0.5, QColor(8, 127, 181, 50))   # #087FB5
        gradient.setColorAt(1.0, QColor(0, 0, 0, 0))

        painter.setBrush(gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QRectF(center_x - current_radius * 2.0, center_y - current_radius * 2.0, current_radius * 4.0, current_radius * 4.0))

        # 2. Dimensional Reactor Core Shell
        core_gradient = QRadialGradient(center_x - 4, center_y - 4, current_radius)
        core_gradient.setColorAt(0.0, QColor(167, 240, 255, 240)) # #A7F0FF Ice-blue
        core_gradient.setColorAt(0.35, QColor(0, 191, 255, 210))  # #00BFFF Electric blue
        core_gradient.setColorAt(0.75, QColor(8, 127, 181, 230))  # #087FB5 Deep holographic
        core_gradient.setColorAt(1.0, QColor(6, 54, 83, 250))     # #063653 Dark blue edge

        painter.setBrush(core_gradient)
        painter.setPen(QPen(QColor(167, 240, 255, 200), 1.2))
        painter.drawEllipse(QRectF(center_x - current_radius, center_y - current_radius, current_radius * 2, current_radius * 2))

        # 3. Concentric Orbital HUD Rings
        # Inner technical ring
        ring_pen_1 = QPen(QColor(167, 240, 255, 140), 0.9, Qt.PenStyle.DashLine)
        painter.setPen(ring_pen_1)
        r1 = current_radius + 4.5 + (math.cos(self.anim_phase * 1.5) * 1.2)
        painter.drawEllipse(QRectF(center_x - r1, center_y - r1, r1 * 2, r1 * 2))

        # Outer rotating arc tracker
        ring_pen_2 = QPen(QColor(0, 191, 255, 180), 1.0)
        painter.setPen(ring_pen_2)
        r2 = current_radius + 9.0
        start_angle = int(self.anim_phase * 50) % 360
        painter.drawArc(QRectF(center_x - r2, center_y - r2, r2 * 2, r2 * 2), start_angle * 16, 90 * 16)

        # 4. Visible Screen / Camera Active Indicator LEDs
        screen_on, camera_on = self._get_perception_flags()
        if screen_on or camera_on:
            led_color = QColor(255, 59, 48, 240) if camera_on else QColor(255, 159, 28, 240)
            painter.setBrush(led_color)
            painter.setPen(QPen(QColor(255, 255, 255, 220), 1.0))
            painter.drawEllipse(QRectF(center_x + 17.0, center_y - 25.0, 8.0, 8.0))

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
        state = (
            self._state_override
            if self._state_override is not None
            else getattr(self.bridge, "current_state", "idle")
        )
        safe_mode = bool(getattr(getattr(getattr(self.bridge, "core", None), "guardian", None), "safe_mode", False))
        screen_on, camera_on = self._get_perception_flags()
        tags = []
        if safe_mode:
            tags.append("SAFE MODE")
        if screen_on:
            tags.append("SCREEN ON")
        if camera_on:
            tags.append("CAM ON")
        mode_tag = f" [{', '.join(tags)}]" if tags else ""
        self.setToolTip(f"NIRA ({state.upper()}){mode_tag} — Click to open console, right-click for menu")
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.old_pos = event.globalPosition().toPoint()
        elif event.button() == Qt.MouseButton.RightButton:
            self.show_context_menu(event.globalPosition().toPoint())

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            if not event.globalPosition().toPoint().isNull():
                delta = event.globalPosition().toPoint() - self.old_pos
                self.move(self.x() + delta.x(), self.y() + delta.y())
                self.old_pos = event.globalPosition().toPoint()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            if (event.globalPosition().toPoint() - self.old_pos).manhattanLength() < 5:
                self.toggle_chat_window()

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
        
        menu.addSeparator()
        
        quit_action = QAction("Terminate NIRA", self)
        quit_action.triggered.connect(self.close_application)
        menu.addAction(quit_action)
        
        menu.exec(global_pos)

    def toggle_chat_window(self):
        if self.bridge is None:
            return
        if self.chat_window is None or not self.chat_window.isVisible():
            self.chat_window = NiraChatWindow(self.bridge)
            self.chat_window.show()
            self.chat_window.input_field.setFocus()
        else:
            self.chat_window.raise_()
            self.chat_window.activateWindow()
            self.chat_window.input_field.setFocus()

    def closeEvent(self, event):
        if hasattr(self, "anim_timer") and self.anim_timer is not None:
            self.anim_timer.stop()
        if self.chat_window is not None and self.chat_window.isVisible():
            self.chat_window.close()
            if self.chat_window.isVisible():
                event.ignore()
                return
        event.accept()

    def close_application(self):
        if self.chat_window is not None and self.chat_window.isVisible():
            self.chat_window.close()
            if self.chat_window.isVisible():
                return
        if hasattr(self, "anim_timer") and self.anim_timer is not None:
            self.anim_timer.stop()
        self.close()
        from PyQt6.QtWidgets import QApplication
        app = QApplication.instance()
        if app is not None:
            app.quit()