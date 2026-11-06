import time
from unittest.mock import MagicMock, patch
from PyQt6.QtWidgets import QApplication
import pytest

from core.bridge import NiraCoreBridge
from core.events.event import NiraEvent
from ui.chat_window import NiraChatWindow
from ui.orb_window import NiraFloatingOrb


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_event_bus_unsubscribe():
    from core.events.bus import EventBus
    bus = EventBus()
    calls = []

    def handler(event):
        calls.append(event)

    bus.subscribe("test.event", handler)
    bus.publish(NiraEvent(name="test.event", data={"x": 1}))
    assert len(calls) == 1

    bus.unsubscribe("test.event", handler)
    bus.publish(NiraEvent(name="test.event", data={"x": 2}))
    assert len(calls) == 1


def test_chat_window_no_duplicate_on_streaming_and_finish(qapp):
    bridge = NiraCoreBridge()
    window = NiraChatWindow(bridge)

    # 1. User message rendered once
    window.input_field.setText("Hello NIRA")
    with patch("ui.chat_window.ChatWorker"):
        window.send_message()

    html = window.chat_display.toHtml()
    assert html.count("Hello NIRA") == 1
    assert "NIRA /" in html

    # 2. Streaming tokens update in place
    window.handle_token("Hello ")
    window.handle_token("human!")
    html_after_stream = window.chat_display.toHtml()
    assert "Hello human!" in html_after_stream
    assert html_after_stream.count("NIRA /") == 1

    # 3. Finished response does not duplicate streamed content
    window.handle_finished({"response": "Hello human!"})
    html_after_finish = window.chat_display.toHtml()
    assert html_after_finish.count("Hello human!") == 1
    assert html_after_finish.count("NIRA /") == 1

    window.close()


def test_chat_window_conversation_history_loading_no_duplicates(qapp):
    bridge = NiraCoreBridge()
    bridge.core.conversation.add_user_message("First user message")
    bridge.core.conversation.add_assistant_message("First assistant reply")

    # Open window - history should load
    window = NiraChatWindow(bridge)
    html = window.chat_display.toHtml()
    assert html.count("First user message") == 1
    assert html.count("First assistant reply") == 1

    # Call load_conversation_history again - should NOT duplicate
    window.load_conversation_history()
    html2 = window.chat_display.toHtml()
    assert html2.count("First user message") == 1
    assert html2.count("First assistant reply") == 1

    window.close()


def test_chat_window_event_bus_no_duplicates(qapp):
    bridge = NiraCoreBridge()
    window = NiraChatWindow(bridge)

    event = NiraEvent(
        name="conversation.user_message",
        data={"content": "External user message"},
    )
    # Trigger external user message event
    bridge.core.events.publish(event)
    html = window.chat_display.toHtml()
    assert html.count("External user message") == 1

    # Publishing same event again does not duplicate
    bridge.core.events.publish(event)
    html = window.chat_display.toHtml()
    assert html.count("External user message") == 1

    window.close()


def test_orb_window_timer_lifecycle_and_close(qapp):
    bridge = NiraCoreBridge()
    orb = NiraFloatingOrb(bridge)
    orb.show()

    assert orb.anim_timer.isActive() is True

    # Calling update_animation safely
    orb.update_animation()
    assert orb.anim_phase > 0.0

    # Closing orb stops timer cleanly
    orb.close()
    assert orb.anim_timer.isActive() is False


def test_orb_window_close_during_speech_prevented(qapp):
    bridge = NiraCoreBridge()
    orb = NiraFloatingOrb(bridge)
    orb.toggle_chat_window()

    chat = orb.chat_window
    assert chat is not None

    # Simulate speaking worker
    mock_speech_worker = MagicMock()
    mock_speech_worker.isRunning.return_value = True
    chat.speech_worker = mock_speech_worker

    # Attempt to close application while speaking
    orb.close_application()

    # Chat should still be visible because close was ignored
    assert chat.isVisible() is True
    # Timer should still be active and orb still functional
    assert orb.anim_timer.isActive() is True

    # Now simulate speech finished
    mock_speech_worker.isRunning.return_value = False
    chat.speech_worker = None

    orb.close_application()
    assert orb.anim_timer.isActive() is False


def test_voice_controller_timeout_safe_fallback():
    from voice.controller import VoiceController

    vc = VoiceController(chat_handler=lambda _text: "", load_whisper=False)
    vc.speaker = MagicMock()

    class ConnectionTimeoutError(Exception):
        pass

    with patch.object(vc, "_speak_edge", side_effect=ConnectionTimeoutError("Connection timed out")):
        vc.speak("Test timeout resilience")
        assert vc.speaker.say.called
        assert vc.speaker.runAndWait.called
        assert vc.state == "idle"


def test_runaway_output_prevention():
    from cognition.engine import CognitiveEngine
    from conversation.manager import ConversationManager
    from memory.manager import MemoryManager
    from memory.store import MemoryStore
    from memory.formation import MemoryFormation
    from cognition.model import LanguageModel

    class RunawayStreamModel(LanguageModel):
        def generate(self, prompt, system_prompt=None):
            return "Hello! How's your day been so far?\n\n(Pronoun reference, maintaining context)\n\nOh, I see you've already greeted me."

        def generate_stream(self, prompt, system_prompt=None):
            tokens = [
                "Hello! ",
                "How's your day been so far?",
                "\n\n",
                "(Pronoun reference, maintaining context)",
                "\n\n",
                "Oh, I see you've already greeted me. That's nice!",
            ]
            for t in tokens:
                yield t

    memory = MemoryManager(store=MemoryStore())
    engine = CognitiveEngine(
        model=RunawayStreamModel(),
        conversation=ConversationManager(),
        memory=memory,
        memory_formation=MemoryFormation(memory=memory),
    )

    forwarded_tokens = []
    response = engine.respond_stream("hi", on_token=forwarded_tokens.append)

    full_output = "".join(forwarded_tokens)
    assert "Hello! How's your day been so far?" in full_output
    assert "maintaining context" not in full_output
    assert "already greeted me" not in full_output
    assert response == "Hello! How's your day been so far?"

    # Also test non-streaming respond()
    non_stream_response = engine.respond("hi")
    assert non_stream_response == "Hello! How's your day been so far?"
    assert "maintaining context" not in non_stream_response


def test_chat_worker_thread_lifecycle_safe(qapp):
    bridge = NiraCoreBridge()
    window = NiraChatWindow(bridge)

    # Simulate worker completion
    worker_mock = MagicMock()
    worker_mock.isRunning.return_value = False
    window.worker = worker_mock

    # handle_finished should NOT prematurely destroy worker
    window.handle_finished({"response": "Test done"})
    # worker should still be held until _cleanup_chat_worker
    assert window.worker is worker_mock

    # _cleanup_chat_worker clears worker safely when not running
    window._cleanup_chat_worker()
    assert window.worker is None

    window.close()

