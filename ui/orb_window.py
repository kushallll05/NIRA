import math
import sys
from PyQt6.QtCore import Qt, QTimer, QPoint
from PyQt6.QtGui import QPainter, QColor, QRadialGradient, QPen
from PyQt6.QtWidgets import QApplication, QWidget
from PyQt6.QtWidgets import QInputDialog, QMessageBox


class NiraFloatingOrb(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.SubWindow
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(120, 120)
        
        # Modes: ambient (default), active, expanded
        self.display_mode = "ambient"
        self.current_state = "idle"
        
        # Dimensions based on display mode
        self.base_radius = 20.0  # Ambient diameter ~40px
        self.pulse_radius = self.base_radius
        self.voice_amplitude = 0.0
        
        # Opacity & scaling settings
        self.opacity_level = 0.90
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_animation)
        self.timer.start(30)
        
        self.old_pos = QPoint()
        self.anim_tick = 0.0

    def set_state(self, state: str):
        self.current_state = state.lower()
        if self.current_state in ["listening", "thinking", "executing", "speaking"]:
            self.display_mode = "active"
            self.base_radius = 26.0  # Active diameter ~52px
        else:
            self.display_mode = "ambient"
            self.base_radius = 20.0

    def set_opacity(self, opacity: float):
        self.opacity_level = max(0.3, min(1.0, opacity))
        self.update()

    def set_voice_amplitude(self, amplitude: float):
        self.voice_amplitude = max(0.0, min(1.0, amplitude))

    def update_animation(self):
        self.anim_tick += 0.15
        
        if self.current_state == "speaking":
            expansion = self.voice_amplitude * 12.0
            breathe = math.sin(self.anim_tick * 6) * 2.5
            self.pulse_radius = self.base_radius + expansion + breathe
        elif self.current_state in ["thinking", "listening", "executing"]:
            self.pulse_radius = self.base_radius + math.sin(self.anim_tick * 3) * 2.0
        else:
            self.pulse_radius = self.base_radius + math.sin(self.anim_tick) * 1.0
            
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        center_x = self.width() / 2
        center_y = self.height() / 2
        
        # State-based accent overrides (Ice Blue, Amber warning, Red critical)
        if self.current_state in ["warning", "amber"]:
            primary_color = QColor(255, 170, 0, int(255 * self.opacity_level))
            edge_color = QColor(255, 220, 150, int(255 * self.opacity_level))
        elif self.current_state in ["critical", "error", "locked"]:
            primary_color = QColor(255, 60, 60, int(255 * self.opacity_level))
            edge_color = QColor(255, 150, 150, int(255 * self.opacity_level))
        else:
            # JARVIS Ice Blue Holographic Palette
            primary_color = QColor(0, 191, 255, int(255 * self.opacity_level))    # #00BFFF
            edge_color = QColor(167, 240, 255, int(255 * self.opacity_level))     # #A7F0FF

        # Outer Soft Glow Layers (Transparent and non-intrusive)
        glow_gradient = QRadialGradient(center_x, center_y, self.pulse_radius * 1.6)
        glow_gradient.setColorAt(0.0, QColor(0, 191, 255, int(100 * self.opacity_level)))
        glow_gradient.setColorAt(0.5, QColor(8, 127, 181, int(40 * self.opacity_level)))   # #087FB5
        glow_gradient.setColorAt(1.0, QColor(3, 10, 18, 0))                               # #030A12
        
        painter.setBrush(glow_gradient)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(int(center_x - 60), int(center_y - 60), 120, 120)

        # Central Holographic Core (Opaque inner core with deep blue surface #063653 and dark navy shadow #030A12)
        core_gradient = QRadialGradient(center_x, center_y - (self.voice_amplitude * 2), self.pulse_radius)
        core_gradient.setColorAt(0.00, edge_color)                                         # #A7F0FF
        core_gradient.setColorAt(0.15, primary_color)                                      # #00BFFF
        core_gradient.setColorAt(0.40, QColor(8, 127, 181, int(240 * self.opacity_level))) # #087FB5
        core_gradient.setColorAt(0.70, QColor(6, 54, 83, int(250 * self.opacity_level)))   # #063653
        core_gradient.setColorAt(1.00, QColor(3, 10, 18, int(255 * self.opacity_level)))   # #030A12
        
        painter.setBrush(core_gradient)
        
        # Restrained edge illumination outline
        border_pen = QPen(edge_color, 1.2)
        painter.setPen(border_pen)
        
        painter.drawEllipse(
            int(center_x - self.pulse_radius), 
            int(center_y - self.pulse_radius), 
            int(self.pulse_radius * 2), 
            int(self.pulse_radius * 2)
        )

    def mouseMoveEvent(self, event):
        if event.buttons() == Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self.old_pos
            self.move(self.pos() + delta)
            self.old_pos = event.globalPosition().toPoint()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:

            self.old_pos = event.globalPosition().toPoint()
            # Single click action: Open quick prompt dialog
            self.open_prompt_input()

    def set_prompt_callback(self, callback):
        """Sets the callback function to handle prompt submissions."""
        self.on_prompt_submitted = callback

    def open_prompt_input(self):
        text, ok = QInputDialog.getText(self, "NIRA Terminal", "Enter prompt for Nira:")
        if ok and text and hasattr(self, 'on_prompt_submitted') and self.on_prompt_submitted:
            self.set_state("thinking")
            self.on_prompt_submitted(text)