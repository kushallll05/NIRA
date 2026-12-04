"""Phase 24 tests: Natural-language multimodal mode commands and Chat UI mode selector."""

from __future__ import annotations

from PyQt6.QtWidgets import QApplication

from core.bridge import NiraCoreBridge
from core.nira import NiraCore
from memory.store import MemoryStore
from ui.chat_window import NiraChatWindow


def test_natural_language_mode_commands_in_chat_and_stream(tmp_path):
    """Explicit mode phrases switch NiraState.interaction_mode without calling the LLM."""
    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))

    r1 = core.chat("reply in text")
    assert "silent" in r1.lower()
    assert core.get_interaction_mode() == "silent"
    assert core.should_speak() is False

    streamed = []
    r2 = core.chat_stream("speak again!", streamed.append)
    assert "voice" in r2.lower()
    assert streamed == [r2]
    assert core.get_interaction_mode() == "voice"
    assert core.should_speak() is True

    r3 = core.chat("enable private mode")
    assert "private" in r3.lower()
    assert core.memory_formation.enabled is False

    r4 = core.chat("do not disturb")
    assert core.get_interaction_mode() == "dnd"
    assert core.should_speak() is False

    r5 = core.chat("normal mode")
    assert core.get_interaction_mode() == "normal"
    assert core.should_speak() is True

    # Normal conversational question containing 'voice' must NOT trigger mode switching
    assert core._try_handle_mode_command("How does voice synthesis work?") is None

    core.stop()


def test_chat_window_mode_button_cycles_and_syncs(tmp_path):
    """NiraChatWindow.mode_btn must cycle interaction_mode and sync with NiraCoreBridge."""
    app = QApplication.instance() or QApplication([])
    assert app is not None

    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))
    bridge = NiraCoreBridge(core=core)
    chat = NiraChatWindow(bridge=bridge)
    try:
        assert chat.mode_btn.text() == "MODE: NORMAL"
        chat.cycle_interaction_mode()
        assert bridge.get_interaction_mode() == "silent"
        assert chat.mode_btn.text() == "MODE: SILENT"

        chat.cycle_interaction_mode()
        assert bridge.get_interaction_mode() == "voice"
        assert chat.mode_btn.text() == "MODE: VOICE"
    finally:
        chat.close()
        core.stop()

