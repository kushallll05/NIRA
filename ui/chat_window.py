from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QTextEdit, QLineEdit, QPushButton, QLabel, QFrame
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtGui import QPainter, QColor, QPen

class NiraChatWindow(QWidget):
    def __init__(self, bridge):
        super().__init__()
        self.bridge = bridge
        self.old_pos = QPoint()
        self.init_ui()

    def init_ui(self):
        self.setWindowTitle("NIRA // INTELLIGENCE CORE")
        self.resize(440, 600)
        
        # Frameless futuristic overlay window with smooth rounded geometry hint
        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Dialog
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(10, 10, 10, 10)
        main_layout.setSpacing(0)

        # Container frame for custom obsidian border styling
        container = QFrame(self)
        container.setStyleSheet("""
            QFrame {
                background-color: #030A12;
                border: 1px solid #087FB5;
                border-radius: 10px;
            }
        """)
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        # --- CUSTOM TITLE BAR / HEADER ---
        title_bar = QWidget()
        title_bar.setFixedHeight(46)
        title_bar.setStyleSheet("background-color: #063653; border-top-left-radius: 9px; border-top-right-radius: 9px; border-bottom: 1px solid #087FB5;")
        title_layout = QHBoxLayout(title_bar)
        title_layout.setContentsMargins(14, 0, 10, 0)

        title_label = QLabel("NIRA // INTELLIGENCE CORE")
        title_label.setStyleSheet("color: #A7F0FF; font-family: Consolas; font-weight: bold; font-size: 13px; border: none; background: transparent;")
        
        status_label = QLabel("● ONLINE · DOLPHIN 3")
        status_label.setStyleSheet("color: #00FF7F; font-family: Consolas; font-size: 11px; border: none; background: transparent;")

        close_btn = QPushButton("✕")
        close_btn.setFixedSize(28, 28)
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #A7F0FF;
                border: none;
                font-weight: bold;
                font-size: 14px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: rgba(255, 0, 0, 150);
                color: #ffffff;
            }
        """)
        close_btn.clicked.connect(self.close)

        title_layout.addWidget(title_label)
        title_layout.addStretch()
        title_layout.addWidget(status_label)
        title_layout.addSpacing(10)
        title_layout.addWidget(close_btn)
        container_layout.addWidget(title_bar)

        # --- CONVERSATION DISPLAY AREA ---
        self.chat_display = QTextEdit()
        self.chat_display.setReadOnly(True)
        self.chat_display.setStyleSheet("""
            QTextEdit {
                background-color: #030A12;
                color: #d4d4d4;
                font-family: Consolas;
                font-size: 13px;
                border: none;
                padding: 12px;
            }
        """)
        container_layout.addWidget(self.chat_display)

        # --- BOTTOM COMPOSER BAR ---
        composer_frame = QWidget()
        composer_frame.setStyleSheet("background-color: #051928; border-bottom-left-radius: 9px; border-bottom-right-radius: 9px; border-top: 1px solid #087FB5;")
        composer_layout = QHBoxLayout(composer_frame)
        composer_layout.setContentsMargins(12, 10, 12, 10)
        composer_layout.setSpacing(8)

        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Talk to Nira...")
        self.input_field.setStyleSheet("""
            QLineEdit {
                background-color: #030A12;
                color: #ffffff;
                font-family: Consolas;
                font-size: 13px;
                padding: 8px 12px;
                border: 1px solid #087FB5;
                border-radius: 6px;
            }
            QLineEdit:focus {
                border: 1px solid #00BFFF;
            }
        """)
        self.input_field.returnPressed.connect(self.send_message)
        composer_layout.addWidget(self.input_field)

        self.send_btn = QPushButton("SEND")
        self.send_btn.setFixedSize(70, 35)
        self.send_btn.setStyleSheet("""
            QPushButton {
                background-color: #087FB5;
                color: #ffffff;
                font-family: Consolas;
                font-weight: bold;
                font-size: 12px;
                border-radius: 6px;
                border: none;
            }
            QPushButton:hover {
                background-color: #00BFFF;
            }
            QPushButton:pressed {
                background-color: #063653;
            }
        """)
        self.send_btn.clicked.connect(self.send_message)
        composer_layout.addWidget(self.send_btn)

        container_layout.addWidget(composer_frame)
        main_layout.addWidget(container)
        self.setLayout(main_layout)

        # Welcome message in futuristic console style
        self.append_system_msg("Neural bridge initialized. Local LLM Dolphin3 active.")

    def append_system_msg(self, text):
        self.chat_display.append(f"<span style='color: #00BFFF;'><b>[CORE]:</b> {text}</span><br>")

    def send_message(self):
        user_text = self.input_field.text().strip()
        if not user_text:
            return

        # Append user message
        self.chat_display.append(f"<span style='color: #A7F0FF;'><b>You:</b> {user_text}</span>")
        self.input_field.clear()

        # Process via backend bridge
        result = self.bridge.process_command(user_text)
        response_text = result.get("response", "Error: No response from bridge.")

        # Append Nira response
        self.chat_display.append(f"<span style='color: #ffffff;'><b>Nira:</b> {response_text}</span><br>")
        
        # Auto-scroll to bottom
        scrollbar = self.chat_display.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    # Window dragging support for custom frameless title bar
    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            if not event.globalPosition().toPoint().isNull():
                delta = event.globalPosition().toPoint() - self.old_pos
                self.move(self.x() + delta.x(), self.y() + delta.y())
                self.old_pos = event.globalPosition().toPoint()