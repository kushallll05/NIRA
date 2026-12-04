
from html import escape
from voice.controller import VoiceController
from voice.pipeline import ConcurrentSpeechPipeline
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTextBrowser,
    QLineEdit,
    QPushButton,
    QLabel,
    QFrame,
)
from PyQt6.QtCore import Qt, QPoint, QThread, QTimer, pyqtSignal

import re
import threading


class ChatWorker(QThread):
    token_received = pyqtSignal(str)
    speech_chunk_ready = pyqtSignal(str)
    finished_response = pyqtSignal(dict)

    def __init__(self, bridge, user_text, speech_pipeline=None, audio=None, sample_rate: int = 16000):
        super().__init__()
        self.bridge = bridge
        self.user_text = user_text
        self.speech_pipeline = speech_pipeline
        self.audio = audio
        self.sample_rate = sample_rate
        self.speech_buffer = ""
        self.speech_enabled = True

    def run(self):
        def on_token(token):
            self.token_received.emit(token)
            if self.speech_pipeline is not None:
                self.speech_pipeline.add_token(token)

        if self.audio is not None and hasattr(self.bridge, "process_voice_command_stream"):
            result = self.bridge.process_voice_command_stream(
                self.user_text,
                on_token,
                audio=self.audio,
                sample_rate=self.sample_rate,
            )
        else:
            result = self.bridge.process_command_stream(
                self.user_text,
                on_token,
            )

        if self.speech_pipeline is not None:
            self.speech_pipeline.finish_text()

        self.finished_response.emit(result)


class MicWorker(QThread):
    stage_changed = pyqtSignal(str)
    captured = pyqtSignal(str, object, str)

    def __init__(self, voice_controller):
        super().__init__()
        self.voice_controller = voice_controller

    def run(self):
        try:
            if hasattr(self.voice_controller, "stop_event") and self.voice_controller.stop_event is not None:
                self.voice_controller.stop_event.clear()
            if (
                getattr(self.voice_controller, "model", None) is None
                and hasattr(self.voice_controller, "ensure_whisper_loaded")
            ):
                self.stage_changed.emit("LOADING VOICE")
                self.voice_controller.ensure_whisper_loaded()
            if (
                hasattr(self.voice_controller, "stop_event")
                and self.voice_controller.stop_event is not None
                and self.voice_controller.stop_event.is_set()
            ):
                self.captured.emit("", None, "")
                return
            self.stage_changed.emit("LISTENING")
            transcript, audio = self.voice_controller.listen_once_with_audio()
            self.captured.emit(str(transcript or "").strip(), audio, "")
        except Exception as exc:
            self.captured.emit("", None, f"{type(exc).__name__}: {exc}")


class WakeWordWorker(QThread):
    stage_changed = pyqtSignal(str)
    wake_triggered = pyqtSignal(str)
    command_captured = pyqtSignal(str, object)
    stopped_with_error = pyqtSignal(str)

    def __init__(self, voice_controller, events=None, is_busy_fn=None):
        super().__init__()
        self.voice_controller = voice_controller
        self.events = events
        self.is_busy_fn = is_busy_fn or (lambda: False)
        self._stop_requested = threading.Event()

    def request_stop(self):
        self._stop_requested.set()
        if hasattr(self.voice_controller, "stop_event") and self.voice_controller.stop_event is not None:
            self.voice_controller.stop_event.set()

    def run(self):
        wake_session = None
        try:
            if hasattr(self.voice_controller, "stop_event") and self.voice_controller.stop_event is not None:
                self.voice_controller.stop_event.clear()
            if (
                getattr(self.voice_controller, "model", None) is None
                and hasattr(self.voice_controller, "ensure_whisper_loaded")
            ):
                self.stage_changed.emit("LOADING VOICE")
                self.voice_controller.ensure_whisper_loaded()
            if self._stop_requested.is_set():
                return
            wake_session = self.voice_controller.create_wake_word_session(events=self.events)
            while not self._stop_requested.is_set():
                if self.is_busy_fn():
                    self.msleep(150)
                    continue
                if hasattr(self.voice_controller, "stop_event") and self.voice_controller.stop_event is not None:
                    self.voice_controller.stop_event.clear()
                if not wake_session.is_active:
                    self.stage_changed.emit("READY")
                    audio = self.voice_controller._record_audio()
                    if self._stop_requested.is_set():
                        break
                    if audio is None or getattr(audio, "size", 0) == 0:
                        continue
                    res = wake_session.process_standby_audio(
                        audio,
                        sample_rate=getattr(self.voice_controller, "SAMPLE_RATE", 16000),
                    )
                    if not res.detected:
                        continue
                    if res.trailing_command:
                        wake_session.touch()
                        self.command_captured.emit(res.trailing_command, audio)
                    else:
                        self.stage_changed.emit("LISTENING")
                        self.wake_triggered.emit("wake")
                else:
                    returned, _reason = wake_session.check_active_transition("")
                    if returned:
                        self.stage_changed.emit("READY")
                        continue
                    self.stage_changed.emit("LISTENING")
                    transcript, audio = self.voice_controller.listen_once_with_audio()
                    if self._stop_requested.is_set():
                        break
                    if not transcript:
                        returned, _reason = wake_session.check_active_transition("")
                        if returned:
                            self.stage_changed.emit("READY")
                        continue
                    returned, _reason = wake_session.check_active_transition(transcript)
                    if returned:
                        self.stage_changed.emit("READY")
                        self.wake_triggered.emit("sleep")
                        continue
                    wake_session.touch()
                    self.command_captured.emit(str(transcript).strip(), audio)
        except Exception as exc:
            if not self._stop_requested.is_set():
                self.stopped_with_error.emit(f"{type(exc).__name__}: {exc}")
        finally:
            if wake_session is not None:
                wake_session.deactivate(reason="shutdown")


class SpeechWorker(QThread):
    finished_speech = pyqtSignal()
    speech_error = pyqtSignal(str)

    def __init__(self, speaker, text):
        super().__init__()
        self.speaker = speaker
        self.text = text

    def run(self):
        try:
            self.speaker.speak(self.text)
        except Exception as exc:
            self.speech_error.emit(
                f"{type(exc).__name__}: {exc}"
            )
        finally:
            self.finished_speech.emit()
class ApprovalWorker(QThread):
    finished_action = pyqtSignal(str, str, dict)

    def __init__(self, bridge, request_id, action):
        super().__init__()
        self.bridge = bridge
        self.request_id = request_id
        self.action = action

    def run(self):
        if self.action == "approve":
            result = self.bridge.approve_action(self.request_id)
        else:
            result = self.bridge.reject_action(self.request_id)

        self.finished_action.emit(
            self.request_id,
            self.action,
            result,
        )
class NiraChatWindow(QWidget):
    voice_amplitude_changed = pyqtSignal(float)
    open_control_center_requested = pyqtSignal()

    BG = "#111111"
    PAPER = "#F0EEE5"
    INK = "#111111"
    ACCENT = "#C6FF00"
    BORDER = "#F0EEE5"
    MUTED = "#888880"

    def __init__(self, bridge):
        super().__init__()
        self.bridge = bridge
        self.control_center = None
        self.old_pos = QPoint()
        self.worker = None
        self.speech_queue = []
        self.speech_queue_active = False
        self.speech_worker = None
        self.speech_pipeline = None
        self.mic_worker = None
        self.wake_worker = None
        self._mic_cancelled = False
        self._resume_wake_after_turn = False
        self.speech_controller = VoiceController(
            chat_handler=lambda _text: "",
            load_whisper=False,
            on_amplitude=self._emit_voice_amplitude,
        )
        self.progress_stage = "READY"
        self.progress_dots = 0

        self.progress_timer = QTimer(self)
        self.progress_timer.setInterval(350)
        self.progress_timer.timeout.connect(self.update_progress)
        self.approval_worker = None
        self.active_approval_ids = set()

        self.approval_timer = QTimer(self)
        self.approval_timer.setInterval(1500)
        self.approval_timer.timeout.connect(self.refresh_approvals)
        self._rendered_messages = set()
        self._processed_event_ids = set()
        self.init_ui()
        self.approval_timer.start()
        self.refresh_approvals()
        self.worker = None
        self.response_started = False
        self._subscribe_events()

    def init_ui(self):
        self.setWindowTitle("NIRA // INTELLIGENCE CORE")
        self.resize(500, 640)

        self.setWindowFlags(
            Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Dialog
        )
        self.setAttribute(
            Qt.WidgetAttribute.WA_TranslucentBackground, True
        )

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(0)

        container = QFrame()
        container.setStyleSheet(
            f"""
            QFrame {{
                background-color: {self.BG};
                border: 2px solid {self.BORDER};
                border-radius: 0px;
            }}
            """
        )

        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 0, 0, 0)
        container_layout.setSpacing(0)

        # Header
        header = QWidget()
        header.setFixedHeight(52)
        header.setStyleSheet(
            f"background-color: {self.ACCENT}; border: none;"
        )

        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(14, 0, 10, 0)

        title = QLabel("NIRA_ / INTELLIGENCE CORE")
        title.setStyleSheet(
            f"""
            color: {self.INK};
            font-family: Consolas;
            font-size: 13px;
            font-weight: bold;
            border: none;
            """
        )

        self.perception_badge = QLabel("")
        self.perception_badge.setStyleSheet(
            f"""
            background: #FF3B30;
            color: #FFFFFF;
            font-family: Consolas;
            font-size: 9px;
            font-weight: bold;
            padding: 2px 6px;
            border: none;
            """
        )
        self.perception_badge.hide()

        self.status_label = QLabel("● LOCAL SYSTEM")
        self.status_label.setStyleSheet(
            f"""
            color: {self.INK};
            font-family: Consolas;
            font-size: 10px;
            font-weight: bold;
            border: none;
            """
        )

        self.ctrl_btn = QPushButton("[CTRL]")
        self.ctrl_btn.setFixedSize(62, 32)
        self.ctrl_btn.setToolTip("Open NIRA Control Center")
        self.ctrl_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {self.BG};
                color: {self.ACCENT};
                border: 2px solid {self.BG};
                border-radius: 0px;
                font-family: Consolas;
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: {self.PAPER};
                color: {self.INK};
            }}
            """
        )
        self.ctrl_btn.clicked.connect(self.open_control_center)

        close_btn = QPushButton("[X]")
        close_btn.setFixedSize(38, 32)
        close_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {self.BG};
                color: {self.ACCENT};
                border: 2px solid {self.BG};
                border-radius: 0px;
                font-family: Consolas;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: {self.PAPER};
                color: {self.INK};
            }}
            """
        )
        close_btn.clicked.connect(self.close)

        header_layout.addWidget(title)
        header_layout.addStretch()
        header_layout.addWidget(self.perception_badge)
        header_layout.addSpacing(6)
        header_layout.addWidget(self.status_label)
        header_layout.addSpacing(8)
        header_layout.addWidget(self.ctrl_btn)
        header_layout.addSpacing(4)
        header_layout.addWidget(close_btn)
        container_layout.addWidget(header)

        # System information strip
        core = getattr(self.bridge, "core", None)
        model_name = getattr(getattr(core, "model", None), "local_model", None)
        model_name = getattr(model_name, "model_name", None)
        if model_name is None:
            model_name = getattr(getattr(core, "model", None), "model_name", "UNKNOWN")

        sys_version = getattr(getattr(core, "identity", None), "version", "001")
        safe_mode = bool(getattr(getattr(core, "guardian", None), "safe_mode", False))
        mode_badge = "     SAFE MODE" if safe_mode else ""

        info_bar = QLabel(
            f"  SYSTEM / {sys_version}     MODEL / {model_name.upper()}{mode_badge}"
        )
        info_bar.setFixedHeight(30)
        info_bar.setStyleSheet(
            f"""
            background: {self.BG};
            color: {self.ACCENT};
            border: none;
            border-bottom: 2px solid {self.BORDER};
            font-family: Consolas;
            font-size: 10px;
            font-weight: bold;
            """
        )
        container_layout.addWidget(info_bar)

        
        # Approval panel
        self.approval_panel = QFrame()
        self.approval_panel.setStyleSheet(
            f"""
            QFrame {{
                background: {self.BG};
                border: none;
                border-bottom: 2px solid {self.BORDER};
            }}
            """
        )
        self.approval_panel.setMaximumHeight(150)

        self.approval_layout = QVBoxLayout(self.approval_panel)
        self.approval_layout.setContentsMargins(12, 8, 12, 8)
        self.approval_layout.setSpacing(6)

        self.approval_title = QLabel("ACTION APPROVAL REQUIRED")
        self.approval_title.setStyleSheet(
            f"""
            color: {self.ACCENT};
            font-family: Consolas;
            font-size: 11px;
            font-weight: bold;
            border: none;
            """
        )

        self.approval_layout.addWidget(self.approval_title)
        self.approval_panel.hide()

        container_layout.addWidget(self.approval_panel)

        # Conversation display
        self.chat_display = QTextBrowser()
        self.chat_display.setReadOnly(True)
        self.chat_display.setOpenExternalLinks(True)
        self.chat_display.setStyleSheet(
            f"""
            QTextBrowser, QTextEdit {{
                background-color: {self.BG};
                color: {self.PAPER};
                font-family: Consolas;
                font-size: 13px;
                border: none;
                padding: 14px;
                selection-background-color: {self.ACCENT};
                selection-color: {self.INK};
            }}
            QScrollBar:vertical {{
                background: {self.BG};
                width: 10px;
                margin: 0px;
            }}
            QScrollBar::handle:vertical {{
                background: {self.ACCENT};
                min-height: 24px;
            }}
            QScrollBar::add-line:vertical,
            QScrollBar::sub-line:vertical {{
                height: 0px;
            }}
            """
        )
        container_layout.addWidget(self.chat_display, 1)

        # Command composer
        composer_frame = QWidget()
        composer_frame.setStyleSheet(
            f"background: {self.PAPER}; border: none;"
        )

        composer_layout = QVBoxLayout(composer_frame)
        composer_layout.setContentsMargins(12, 10, 12, 10)
        composer_layout.setSpacing(8)

        composer_header = QHBoxLayout()
        composer_header.setContentsMargins(0, 0, 0, 0)

        command_label = QLabel("INPUT / ENTER COMMAND")
        command_label.setStyleSheet(
            f"""
            color: {self.INK};
            font-family: Consolas;
            font-size: 10px;
            font-weight: bold;
            border: none;
            """
        )
        composer_header.addWidget(command_label)
        composer_header.addStretch()

        self.mode_btn = QPushButton("MODE: NORMAL")
        self.mode_btn.setFixedHeight(22)
        self.mode_btn.setToolTip(
            "Cycle interaction mode: normal, silent, voice, dnd, private"
        )
        self.mode_btn.clicked.connect(self.cycle_interaction_mode)
        self._sync_mode_button()
        composer_header.addWidget(self.mode_btn)

        self.wake_btn = QPushButton("WAKE: OFF")
        self.wake_btn.setCheckable(True)
        self.wake_btn.setFixedHeight(22)
        self.wake_btn.setToolTip(
            "Toggle hands-free 'Hey Nira' wake-word standby listening"
        )
        self._apply_wake_button_style(False)
        self.wake_btn.clicked.connect(self.toggle_wake_mode)
        composer_header.addWidget(self.wake_btn)

        composer_layout.addLayout(composer_header)

        input_row = QHBoxLayout()
        input_row.setSpacing(8)

        self.input_field = QLineEdit()
        self.input_field.setPlaceholderText("Type or speak your command...")
        self.input_field.setMinimumHeight(42)
        self.input_field.setStyleSheet(
            f"""
            QLineEdit {{
                background: {self.PAPER};
                color: {self.INK};
                font-family: Consolas;
                font-size: 13px;
                padding: 8px;
                border: 2px solid {self.INK};
                border-radius: 0px;
            }}
            QLineEdit:focus {{
                border: 2px solid #536B00;
            }}
            """
        )
        self.input_field.returnPressed.connect(self.send_message)
        input_row.addWidget(self.input_field, 1)

        self.mic_btn = QPushButton("MIC")
        self.mic_btn.setFixedSize(72, 42)
        self.mic_btn.setToolTip(
            "Click to speak (Whisper STT + Speaker ID). Click again while listening to stop."
        )
        self._apply_mic_button_style(False)
        self.mic_btn.clicked.connect(self.toggle_mic_capture)
        input_row.addWidget(self.mic_btn)

        self.send_btn = QPushButton("SEND >")
        self.send_btn.setFixedSize(92, 42)
        self.send_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {self.ACCENT};
                color: {self.INK};
                border: 2px solid {self.INK};
                border-radius: 0px;
                font-family: Consolas;
                font-weight: bold;
                font-size: 12px;
            }}
            QPushButton:hover {{
                background: {self.INK};
                color: {self.ACCENT};
                border: 2px solid {self.INK};
            }}
            QPushButton:pressed {{
                background: {self.MUTED};
                color: {self.PAPER};
            }}
            """
        )
        self.send_btn.clicked.connect(self.send_message)
        input_row.addWidget(self.send_btn)

        composer_layout.addLayout(input_row)
        container_layout.addWidget(composer_frame)

        footer = QLabel("NIRA / LOCAL INTELLIGENCE / BUILD 001")
        footer.setFixedHeight(27)
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setStyleSheet(
            f"""
            background: {self.BG};
            color: {self.MUTED};
            border: none;
            border-top: 2px solid {self.BORDER};
            font-family: Consolas;
            font-size: 9px;
            """
        )
        container_layout.addWidget(footer)

        main_layout.addWidget(container)

        self.append_system_msg(
            "Neural bridge initialized. Local model ready."
        )
        self.load_conversation_history()
        self.input_field.setFocus()

    @staticmethod
    def _format_html_links(text: str) -> str:
        """Escape HTML, preserve line breaks, and highlight clickable HTTP/HTTPS URLs."""
        escaped = escape(str(text)).replace("\n", "<br/>")
        if "http://" not in escaped and "https://" not in escaped:
            return escaped
        return re.sub(
            r"(https?://[^\s<>\"'\)]+)",
            r'<a href="\1" style="color:#C6FF00; text-decoration:underline;">\1</a>',
            escaped,
        )

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)

    def scroll_to_bottom(self):
        scrollbar = self.chat_display.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def append_system_msg(self, text):
        safe_text = escape(str(text))
        self.chat_display.append(
            f'<p style="color:{self.ACCENT};">'
            f'<b>[CORE]</b> {safe_text}</p>'
        )
        self.scroll_to_bottom()

    def load_conversation_history(self):
        if hasattr(self.bridge, "get_conversation_history"):
            messages = self.bridge.get_conversation_history()
        else:
            conversation = getattr(getattr(self.bridge, "core", None), "conversation", None)
            messages = conversation.get_messages() if conversation else []
        if not messages:
            return
        for msg in messages:
            msg_key = (msg.role, msg.content, getattr(msg, "timestamp", None))
            if msg_key in self._rendered_messages:
                continue
            self._rendered_messages.add(msg_key)

            if msg.role == "user":
                self.chat_display.append(
                    f'<p style="color:{self.ACCENT};">'
                    f'<b>YOU /</b> {escape(msg.content)}</p>'
                )
            elif msg.role == "assistant":
                self.chat_display.append(
                    f'<p style="color:{self.PAPER};">'
                    f'<b>NIRA /</b> {escape(msg.content)}</p>'
                )

        self.scroll_to_bottom()

    def _refresh_perception_badge(self, _event=None):
        core = getattr(self.bridge, "core", None)
        if core is None or not hasattr(core, "perception_status"):
            return
        try:
            st = core.perception_status()
            scr = bool(st.get("screen", {}).get("active"))
            cam = bool(st.get("camera", {}).get("active"))
            parts = []
            if scr:
                parts.append("SCREEN LIVE")
            if cam:
                parts.append("CAM LIVE")
            if parts:
                self.perception_badge.setText("● " + " + ".join(parts))
                self.perception_badge.show()
            else:
                self.perception_badge.hide()
        except Exception:
            pass

    def _subscribe_events(self):
        events = getattr(getattr(self.bridge, "core", None), "events", None)
        if events is not None:
            self._user_msg_handler = self._handle_event_user_message
            self._asst_msg_handler = self._handle_event_assistant_message
            self._step_started_handler = self._handle_step_started
            self._perception_handler = self._refresh_perception_badge
            events.subscribe("conversation.user_message", self._user_msg_handler)
            events.subscribe("conversation.assistant_message", self._asst_msg_handler)
            events.subscribe("autonomy.step_started", self._step_started_handler)
            events.subscribe("security.screen_access_granted", self._perception_handler)
            events.subscribe("security.screen_access_revoked", self._perception_handler)
            events.subscribe("security.camera_access_granted", self._perception_handler)
            events.subscribe("security.camera_access_revoked", self._perception_handler)
        self._refresh_perception_badge()

    def _unsubscribe_events(self):
        events = getattr(getattr(self.bridge, "core", None), "events", None)
        if events is not None and hasattr(events, "unsubscribe"):
            if hasattr(self, "_user_msg_handler"):
                events.unsubscribe("conversation.user_message", self._user_msg_handler)
            if hasattr(self, "_asst_msg_handler"):
                events.unsubscribe("conversation.assistant_message", self._asst_msg_handler)
            if hasattr(self, "_step_started_handler"):
                events.unsubscribe("autonomy.step_started", self._step_started_handler)
            if hasattr(self, "_perception_handler"):
                events.unsubscribe("security.screen_access_granted", self._perception_handler)
                events.unsubscribe("security.screen_access_revoked", self._perception_handler)
                events.unsubscribe("security.camera_access_granted", self._perception_handler)
                events.unsubscribe("security.camera_access_revoked", self._perception_handler)

    def _handle_step_started(self, event):
        desc = str(event.data.get("description", "")).lower()
        if any(w in desc for w in ("research", "search", "google", "duckduckgo")):
            self.set_progress("SEARCHING")
        elif any(w in desc for w in ("read", "open url", "extract", "download")):
            self.set_progress("READING")
        elif "summar" in desc:
            self.set_progress("PREPARING")
        elif desc:
            self.set_progress("EXECUTING")

    def _handle_event_user_message(self, event):
        if hasattr(event, "event_id"):
            if event.event_id in self._processed_event_ids:
                return
            self._processed_event_ids.add(event.event_id)

        content = event.data.get("content", "")
        if self.worker is not None and getattr(self.worker, "user_text", None) == content:
            return
        msg_key = ("user", content, getattr(event, "timestamp", None))
        if msg_key in self._rendered_messages:
            return
        self._rendered_messages.add(msg_key)
        self.chat_display.append(
            f'<p style="color:{self.ACCENT};">'
            f'<b>YOU /</b> {escape(content)}</p>'
        )
        self.scroll_to_bottom()

    def _handle_event_assistant_message(self, event):
        if hasattr(event, "event_id"):
            if event.event_id in self._processed_event_ids:
                return
            self._processed_event_ids.add(event.event_id)

        content = event.data.get("content", "")
        if self.worker is not None or self.response_started:
            return
        msg_key = ("assistant", content, getattr(event, "timestamp", None))
        if msg_key in self._rendered_messages:
            return
        self._rendered_messages.add(msg_key)
        if "http://" in content or "https://" in content:
            formatted = self._format_html_links(content)
            self.chat_display.append(
                f'<p style="color:{self.PAPER};">'
                f'<b>NIRA /</b> {formatted}</p>'
            )
        else:
            self.chat_display.append(
                f'<p style="color:{self.PAPER};">'
                f'<b>NIRA /</b> {escape(content).replace(chr(10), "<br/>")}</p>'
            )
        self.scroll_to_bottom()

    
    def refresh_approvals(self):
        if self.approval_worker is not None:
            if self.approval_worker.isRunning():
                return

        try:
            approvals = self.bridge.get_pending_approvals()
        except Exception as exc:
            print(f"[NIRA APPROVAL ERROR] {exc}", flush=True)
            return

        while self.approval_layout.count() > 1:
            item = self.approval_layout.takeAt(1)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not approvals:
            self.approval_panel.hide()
            self.active_approval_ids.clear()
            return

        self.approval_panel.show()

        for approval in approvals:
            request_id = approval["request_id"]
            tool_name = approval.get("tool_name", "Unknown tool")
            reason = approval.get("reason", "No reason provided")
            arguments = approval.get("arguments", {})

            self.active_approval_ids.add(request_id)

            details = QLabel(
                f"TOOL: {tool_name}\n"
                f"REASON: {reason}\n"
                f"ARGUMENTS: {arguments}"
            )
            details.setWordWrap(True)
            details.setStyleSheet(
                f"""
                color: {self.PAPER};
                font-family: Consolas;
                font-size: 10px;
                border: none;
                """
            )

            self.approval_layout.addWidget(details)

            button_row = QHBoxLayout()

            approve_btn = QPushButton("APPROVE")
            reject_btn = QPushButton("REJECT")

            for button in (approve_btn, reject_btn):
                button.setFixedHeight(30)
                button.setStyleSheet(
                    f"""
                    QPushButton {{
                        background: {self.ACCENT};
                        color: {self.INK};
                        border: 1px solid {self.ACCENT};
                        font-family: Consolas;
                        font-weight: bold;
                    }}
                    QPushButton:hover {{
                        background: {self.INK};
                        color: {self.ACCENT};
                    }}
                    """
                )

            reject_btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: {self.BG};
                    color: {self.PAPER};
                    border: 1px solid {self.PAPER};
                    font-family: Consolas;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background: {self.PAPER};
                    color: {self.INK};
                }}
                """
            )

            approve_btn.clicked.connect(
                lambda checked=False, rid=request_id:
                self.handle_approval(rid, "approve")
            )

            reject_btn.clicked.connect(
                lambda checked=False, rid=request_id:
                self.handle_approval(rid, "reject")
            )

            button_row.addWidget(approve_btn)
            button_row.addWidget(reject_btn)

            self.approval_layout.addLayout(button_row)

    def handle_approval(self, request_id, action):
        if self.approval_worker is not None:
            if self.approval_worker.isRunning():
                return

        self.approval_panel.setEnabled(False)
        self.set_progress("APPROVAL PROCESSING")

        self.approval_worker = ApprovalWorker(
            self.bridge,
            request_id,
            action,
        )

        self.approval_worker.finished_action.connect(
            self.handle_approval_finished
        )

        self.approval_worker.start()

    def handle_approval_finished(self, request_id, action, result):
        if self.approval_worker is not None:
            self.approval_worker.wait()

        self.approval_panel.setEnabled(True)

        if result.get("waiting_for_approval"):
            self.append_system_msg(
                "Another action requires your approval."
            )

        elif result.get("success"):
            message = (
                result.get("message")
                or (
                    "Action approved."
                    if action == "approve"
                    else "Action rejected."
                )
            )
            self.append_system_msg(message)

        else:
            self.append_system_msg(
                f"Approval operation failed: "
                f"{result.get('error', 'Unknown error')}"
            )

        self.approval_worker = None
        self.set_progress("READY")
        self.refresh_approvals()


    def _apply_mic_button_style(self, listening: bool):
        if listening:
            self.mic_btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: #FF3B30;
                    color: #FFFFFF;
                    border: 2px solid {self.INK};
                    border-radius: 0px;
                    font-family: Consolas;
                    font-weight: bold;
                    font-size: 12px;
                }}
                QPushButton:hover {{
                    background: #D92B20;
                    color: #FFFFFF;
                }}
                QPushButton:disabled {{
                    background: {self.MUTED};
                    color: {self.PAPER};
                }}
                """
            )
        else:
            self.mic_btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: {self.BG};
                    color: {self.ACCENT};
                    border: 2px solid {self.INK};
                    border-radius: 0px;
                    font-family: Consolas;
                    font-weight: bold;
                    font-size: 12px;
                }}
                QPushButton:hover {{
                    background: {self.INK};
                    color: {self.PAPER};
                    border: 2px solid {self.INK};
                }}
                QPushButton:disabled {{
                    background: {self.MUTED};
                    color: {self.PAPER};
                }}
                """
            )

    def _apply_wake_button_style(self, active: bool):
        if active:
            self.wake_btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: {self.ACCENT};
                    color: {self.INK};
                    border: 1px solid {self.INK};
                    border-radius: 0px;
                    font-family: Consolas;
                    font-size: 9px;
                    font-weight: bold;
                    padding: 0 8px;
                }}
                QPushButton:hover {{
                    background: {self.INK};
                    color: {self.ACCENT};
                }}
                """
            )
        else:
            self.wake_btn.setStyleSheet(
                f"""
                QPushButton {{
                    background: {self.PAPER};
                    color: {self.INK};
                    border: 1px solid {self.MUTED};
                    border-radius: 0px;
                    font-family: Consolas;
                    font-size: 9px;
                    font-weight: bold;
                    padding: 0 8px;
                }}
                QPushButton:hover {{
                    background: {self.INK};
                    color: {self.ACCENT};
                }}
                """
            )

    def _sync_mode_button(self):
        mode = "normal"
        if hasattr(self.bridge, "get_interaction_mode"):
            try:
                mode = str(self.bridge.get_interaction_mode() or "normal").lower()
            except Exception:
                mode = "normal"
        self.mode_btn.setText(f"MODE: {mode.upper()}")
        highlighted = mode in {"silent", "dnd", "private"}
        bg = self.ACCENT if highlighted else self.PAPER
        border = self.INK if highlighted else self.MUTED
        self.mode_btn.setStyleSheet(
            f"""
            QPushButton {{
                background: {bg};
                color: {self.INK};
                border: 1px solid {border};
                border-radius: 0px;
                font-family: Consolas;
                font-size: 9px;
                font-weight: bold;
                padding: 0 8px;
            }}
            QPushButton:hover {{
                background: {self.INK};
                color: {self.ACCENT};
            }}
            """
        )

    def cycle_interaction_mode(self):
        order = ("normal", "silent", "voice", "dnd", "private")
        current = "normal"
        if hasattr(self.bridge, "get_interaction_mode"):
            current = str(self.bridge.get_interaction_mode() or "normal").lower()
        idx = order.index(current) if current in order else 0
        next_mode = order[(idx + 1) % len(order)]
        if hasattr(self.bridge, "set_interaction_mode"):
            self.bridge.set_interaction_mode(next_mode)
        self._sync_mode_button()

    def _is_voice_busy(self) -> bool:
        return bool(
            (self.worker is not None and self.worker.isRunning())
            or (self.mic_worker is not None and self.mic_worker.isRunning())
            or (self.speech_pipeline is not None and self.speech_pipeline.isRunning())
        )

    def toggle_mic_capture(self):
        if self.mic_worker is not None and self.mic_worker.isRunning():
            self._mic_cancelled = True
            if hasattr(self.speech_controller, "stop_event"):
                self.speech_controller.stop_event.set()
            self.mic_btn.setEnabled(False)
            self.mic_btn.setText("...")
            return

        if self.worker is not None:
            if self.worker.isRunning():
                return
            self.worker.wait()
            self.worker = None

        if self.speech_pipeline is not None and self.speech_pipeline.isRunning():
            self.speech_pipeline.stop()

        if self.wake_btn.isChecked() and self.wake_worker is not None:
            self._resume_wake_after_turn = True
            self._stop_wake_worker()

        self._mic_cancelled = False
        self.bridge.current_state = "listening"
        self.input_field.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.mic_btn.setText("STOP")
        self._apply_mic_button_style(True)
        self.set_progress("LISTENING")
        self.progress_timer.start()

        self.mic_worker = MicWorker(self.speech_controller)
        self.mic_worker.stage_changed.connect(self.set_progress)
        self.mic_worker.captured.connect(self._handle_mic_captured)
        self.mic_worker.finished.connect(self._cleanup_mic_worker)
        self.mic_worker.start()

    def _cleanup_mic_worker(self):
        if self.mic_worker is not None and not self.mic_worker.isRunning():
            self.mic_worker = None

    def _handle_mic_captured(self, transcript: str, audio, error_msg: str):
        self.progress_timer.stop()
        self.mic_btn.setEnabled(True)
        self.mic_btn.setText("MIC")
        self._apply_mic_button_style(False)
        self.input_field.setEnabled(True)
        self.send_btn.setEnabled(True)

        clean_text = str(transcript or "").strip()
        if error_msg:
            self.bridge.current_state = "idle"
            self.set_progress("READY")
            self.append_system_msg(f"Voice input error: {error_msg}")
            self._maybe_resume_wake()
            return

        if not clean_text:
            self.bridge.current_state = "idle"
            self.set_progress("READY")
            if not self._mic_cancelled:
                self.append_system_msg("No clear speech detected.")
            self._maybe_resume_wake()
            return

        self._submit_user_message(clean_text, audio=audio)

    def toggle_wake_mode(self, checked: bool):
        if checked:
            if self.mic_worker is not None and self.mic_worker.isRunning():
                self.wake_btn.setChecked(False)
                self.append_system_msg(
                    "Finish active mic capture before enabling wake standby."
                )
                return
            self._apply_wake_button_style(True)
            self.wake_btn.setText("WAKE: ON")
            self._start_wake_worker()
        else:
            self._resume_wake_after_turn = False
            self._stop_wake_worker()
            self._apply_wake_button_style(False)
            self.wake_btn.setText("WAKE: OFF")
            if not self._is_voice_busy():
                self.bridge.current_state = "idle"
                self.set_progress("READY")

    def _start_wake_worker(self):
        self._stop_wake_worker()
        if hasattr(self.speech_controller, "stop_event"):
            self.speech_controller.stop_event.clear()
        events = getattr(getattr(self.bridge, "core", None), "events", None)
        self.wake_worker = WakeWordWorker(
            self.speech_controller,
            events=events,
            is_busy_fn=self._is_voice_busy,
        )
        self.wake_worker.stage_changed.connect(self._handle_wake_stage)
        self.wake_worker.wake_triggered.connect(self._handle_wake_event)
        self.wake_worker.command_captured.connect(self._handle_wake_command)
        self.wake_worker.stopped_with_error.connect(self._handle_wake_error)
        self.wake_worker.finished.connect(self._cleanup_wake_worker)
        self.wake_worker.start()
        self.set_progress("READY")

    def _stop_wake_worker(self):
        if self.wake_worker is not None:
            self.wake_worker.request_stop()
            if self.wake_worker.isRunning():
                self.wake_worker.wait(2000)
            self.wake_worker = None

    def _cleanup_wake_worker(self):
        if self.wake_worker is not None and not self.wake_worker.isRunning():
            self.wake_worker = None

    def _maybe_resume_wake(self):
        if (
            self._resume_wake_after_turn
            and self.wake_btn.isChecked()
            and self.wake_worker is None
            and not self._is_voice_busy()
        ):
            self._resume_wake_after_turn = False
            self._start_wake_worker()

    def _handle_wake_stage(self, stage: str):
        if self.worker is not None and self.worker.isRunning():
            return
        if self.mic_worker is not None and self.mic_worker.isRunning():
            return
        if stage == "LISTENING":
            self.bridge.current_state = "listening"
        elif stage == "READY" and not (
            self.speech_pipeline is not None and self.speech_pipeline.isRunning()
        ):
            self.bridge.current_state = "idle"
        self.set_progress(stage)

    def _handle_wake_event(self, kind: str):
        if kind == "wake":
            self.bridge.current_state = "listening"
            self.set_progress("LISTENING")
            self.append_system_msg("Wake word detected. Listening...")
        elif kind == "sleep":
            self.bridge.current_state = "idle"
            self.set_progress("READY")
            self.append_system_msg("Returned to wake standby.")

    def _handle_wake_command(self, transcript: str, audio):
        if self.worker is not None and self.worker.isRunning():
            return
        clean_text = str(transcript or "").strip()
        if clean_text:
            self._submit_user_message(clean_text, audio=audio)

    def _handle_wake_error(self, error_msg: str):
        self._resume_wake_after_turn = False
        self.wake_btn.setChecked(False)
        self.wake_btn.setText("WAKE: OFF")
        self._apply_wake_button_style(False)
        self.bridge.current_state = "idle"
        self.set_progress("READY")
        self.append_system_msg(f"Wake standby error: {error_msg}")

    def send_message(self):
        user_text = self.input_field.text().strip()
        if not user_text:
            return
        self.input_field.clear()
        self._submit_user_message(user_text, audio=None)

    def _submit_user_message(self, user_text: str, audio=None):
        user_text = str(user_text or "").strip()
        if not user_text:
            return

        if self.worker is not None:
            if self.worker.isRunning():
                return
            self.worker.wait()
            self.worker = None

        if self.speech_pipeline is not None and self.speech_pipeline.isRunning():
            self.speech_pipeline.stop()

        self.chat_display.append(
            f'<p style="color:{self.ACCENT};">'
            f'<b>YOU /</b> {escape(user_text)}</p>'
        )
        self.chat_display.append(
            f'<p style="color:{self.PAPER};">'
            f'<b>NIRA /</b> <span id="stream"></span></p>'
        )
        self.scroll_to_bottom()

        self.response_started = False
        self.input_field.setEnabled(False)
        self.mic_btn.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.send_btn.setText("THINKING...")

        self.set_progress("THINKING")
        self.progress_timer.start()

        # Concurrent 3-stage speech pipeline
        self.speech_pipeline = ConcurrentSpeechPipeline(
            voice_controller=self.speech_controller,
            bridge=self.bridge,
        )
        self.speech_pipeline.speech_started.connect(
            self.handle_pipeline_speech_started
        )
        self.speech_pipeline.speech_finished.connect(
            self.handle_pipeline_speech_finished
        )
        self.speech_pipeline.pipeline_idle.connect(
            self.handle_pipeline_idle
        )
        self.speech_pipeline.amplitude_changed.connect(
            self._emit_voice_amplitude
        )
        self.speech_pipeline.start()
        self.speech_worker = self.speech_pipeline

        if audio is not None:
            self.worker = ChatWorker(
                self.bridge,
                user_text,
                self.speech_pipeline,
                audio=audio,
            )
        else:
            self.worker = ChatWorker(
                self.bridge,
                user_text,
                self.speech_pipeline,
            )
        self.worker.token_received.connect(self.handle_token)
        self.worker.finished_response.connect(self.handle_finished)
        self.worker.finished.connect(self._cleanup_chat_worker)
        self.worker.start()

    def _emit_voice_amplitude(self, amplitude: float):
        try:
            self.voice_amplitude_changed.emit(max(0.0, min(1.0, float(amplitude))))
        except RuntimeError:
            pass

    def open_control_center(self):
        if self.receivers(self.open_control_center_requested) > 0:
            self.open_control_center_requested.emit()
            return
        from ui.control_center import NiraControlCenterWindow

        if self.control_center is None:
            self.control_center = NiraControlCenterWindow(bridge=self.bridge)
        self.control_center.refresh_all()
        self.control_center.show()
        self.control_center.raise_()
        self.control_center.activateWindow()

    def _cleanup_chat_worker(self):
        if self.worker is not None and not self.worker.isRunning():
            self.worker = None

    def handle_pipeline_speech_started(self):
        self.bridge.current_state = "speaking"

    def handle_pipeline_speech_finished(self):
        self._emit_voice_amplitude(0.0)

    def handle_pipeline_idle(self):
        self.bridge.current_state = "idle"
        self._emit_voice_amplitude(0.0)
        self.set_progress("READY")
        self.speech_worker = None
        self._maybe_resume_wake()

    def handle_token(self, token):
        if not token:
            return
        if self.progress_stage != "GENERATING":
            self.set_progress("GENERATING")
        cursor = self.chat_display.textCursor()
        cursor.movePosition(cursor.MoveOperation.End)
        cursor.insertText(token)
        self.chat_display.setTextCursor(cursor)
        self.chat_display.ensureCursorVisible()
        self.response_started = True

    def handle_finished(self, result):
        self.progress_timer.stop()
        self.set_progress("COMPLETE")

        response = str(result.get("response", "")).strip()

        if not self.response_started:
            if response:
                cursor = self.chat_display.textCursor()
                cursor.movePosition(cursor.MoveOperation.End)
                if "http://" in response or "https://" in response:
                    cursor.insertHtml(self._format_html_links(response))
                else:
                    cursor.insertText(response)
                self.chat_display.setTextCursor(cursor)
                self.chat_display.ensureCursorVisible()
            else:
                self.append_system_msg("No response received.")
            self.response_started = True

        conversation = getattr(getattr(self.bridge, "core", None), "conversation", None)
        if conversation:
            for msg in conversation.get_messages():
                self._rendered_messages.add(
                    (msg.role, msg.content, getattr(msg, "timestamp", None))
                )

        self.scroll_to_bottom()

        self.input_field.setEnabled(True)
        self.mic_btn.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.send_btn.setText("SEND >")
        self.input_field.setFocus()

        if (
            self.speech_pipeline is not None
            and self.speech_pipeline.isRunning()
        ):
            self.bridge.current_state = "speaking"
        else:
            self.bridge.current_state = "idle"
            QTimer.singleShot(
                1500,
                lambda: self.set_progress("READY") if self.progress_stage == "COMPLETE" else None
            )
            self._maybe_resume_wake()




    def handle_speech_finished(self):
        self.speech_worker = None
        self.start_next_speech()



    def enqueue_speech(self, text):
        if text.strip():
            self.speech_queue.append(text.strip())
            self.start_next_speech()

    def start_next_speech(self):
        if self.speech_worker is not None:
            return

        if not self.speech_queue:
            self.speech_queue_active = False
            self.bridge.current_state = "idle"
            return

        self.speech_queue_active = True
        self.bridge.current_state = "speaking"

        text = self.speech_queue.pop(0)
        self.speech_worker = SpeechWorker(self.speech_controller, text)
        self.speech_worker.finished_speech.connect(
            self.handle_speech_finished
        )
        self.speech_worker.speech_error.connect(
            lambda error: print(f"[NIRA TTS ERROR] {error}", flush=True)
        )
        self.speech_worker.start()



    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            current_pos = event.globalPosition().toPoint()
            if not current_pos.isNull():
                delta = current_pos - self.old_pos
                self.move(self.pos() + delta)
                self.old_pos = current_pos
    def set_progress(self, stage):
        try:
            if not hasattr(self, "status_label") or self.status_label is None:
                return
            self.progress_stage = stage
            self.progress_dots = 0
            self.update_progress()
        except RuntimeError:
            pass


    def update_progress(self):
        if self.progress_stage == "READY":
            if hasattr(self, "wake_btn") and self.wake_btn.isChecked():
                self.status_label.setText("● WAKE STANDBY")
            else:
                self.status_label.setText("● LOCAL SYSTEM")
            return

        self.progress_dots = (self.progress_dots + 1) % 4
        dots = "." * self.progress_dots

        labels = {
            "LOADING VOICE": "LOADING VOICE",
            "LISTENING": "LISTENING",
            "THINKING": "ANALYZING INPUT",
            "SEARCHING": "SEARCHING THE WEB",
            "READING": "READING SOURCES",
            "PREPARING": "PREPARING ANSWER",
            "GENERATING": "GENERATING RESPONSE",
            "EXECUTING": "EXECUTING ACTION",
            "COMPLETE": "TASK COMPLETE",
        }

        label = labels.get(self.progress_stage, self.progress_stage)
        self.status_label.setText(f"● {label}{dots}")



    def closeEvent(self, event):
        if self.wake_worker is not None:
            self._stop_wake_worker()

        if self.mic_worker is not None and self.mic_worker.isRunning():
            if hasattr(self.speech_controller, "stop_event"):
                self.speech_controller.stop_event.set()
            self.mic_worker.wait(2000)

        if self.worker is not None and self.worker.isRunning():
            self.worker.wait(3000)

            if self.worker.isRunning():
                print(
                    "[NIRA] Chat is still processing. "
                    "Wait for the response before closing.",
                    flush=True,
                )
                event.ignore()
                return

        if (
            self.speech_worker is not None
            and self.speech_worker.isRunning()
        ):
            if hasattr(self.speech_worker, "wait"):
                self.speech_worker.wait(3000)
            if self.speech_worker.isRunning():
                print(
                    "[NIRA] Emma is still speaking. "
                    "Wait for playback to finish before closing.",
                    flush=True,
                )
                event.ignore()
                return
                
        if (
            self.approval_worker is not None
            and self.approval_worker.isRunning()
        ):
            self.approval_worker.wait(3000)
            if self.approval_worker.isRunning():
                print(
                    "[NIRA] An approval action is still processing. "
                    "Wait before closing.",
                    flush=True,
                )
                event.ignore()
                return

        if self.speech_pipeline is not None:
            self.speech_pipeline.stop()
        if self.control_center is not None and self.control_center.isVisible():
            self.control_center.close()
        self._emit_voice_amplitude(0.0)

        self._unsubscribe_events()
        self.approval_timer.stop()
        self.progress_timer.stop()

        event.accept()

