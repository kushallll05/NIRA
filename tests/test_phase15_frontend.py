from unittest.mock import MagicMock, patch
import time
import numpy as np
from PyQt6.QtWidgets import QApplication
import pytest

from autonomy.planning import Plan, PlanStep
from cognition.model import LanguageModel
from core.bridge import NiraCoreBridge
from core.nira import NiraCore
from evolution.versions.registry import VersionEntry
from memory.store import MemoryStore
from ui.chat_window import NiraChatWindow
from ui.control_center import NiraControlCenterWindow
from ui.orb_window import NiraFloatingOrb
from ui.preferences import OrbPreferences, UIPreferencesStore
from voice.controller import VoiceController
from voice.pipeline import ConcurrentSpeechPipeline, calculate_normalized_rms


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class _FakeModel(LanguageModel):
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "ok"


def _make_isolated_bridge(tmp_path) -> NiraCoreBridge:
    store = MemoryStore(database_path=str(tmp_path / "phase15_test.db"))
    core = NiraCore(model=_FakeModel(), memory_store=store)
    core.experience_journal.storage_path = tmp_path / "exp_journal.json"
    core.workflow_store.storage_path = tmp_path / "workflows.json"
    core.evolution_engine.version_registry.registry_path = tmp_path / "evo_versions.json"
    return NiraCoreBridge(core=core)


def test_calculate_normalized_rms_bounds_and_edge_cases():
    assert calculate_normalized_rms(None) == 0.0
    assert calculate_normalized_rms(np.array([], dtype=np.int16)) == 0.0
    assert calculate_normalized_rms(np.zeros(256, dtype=np.int16)) == 0.0

    quiet = (np.ones(256, dtype=np.float32) * 0.05)
    amp_quiet = calculate_normalized_rms(quiet)
    assert 0.1 < amp_quiet < 0.3

    clipped = np.full(256, 32767, dtype=np.int16)
    assert calculate_normalized_rms(clipped) == 1.0


def test_concurrent_speech_pipeline_emits_and_resets_amplitude(qapp):
    vc = MagicMock()
    tone = (np.sin(np.linspace(0, 8 * np.pi, 1024)) * 12000).astype(np.int16)
    vc.synthesize_chunk.return_value = tone
    vc.audio_player = MagicMock()

    emitted: list[float] = []
    pipeline = ConcurrentSpeechPipeline(
        voice_controller=vc,
        on_amplitude=emitted.append,
    )
    pipeline.start()
    pipeline.add_token("Hello human world! This triggers synthesis now.")
    pipeline.finish_text()

    deadline = time.monotonic() + 3.0
    while pipeline.is_running() and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)

    assert vc.audio_player.play.called
    assert any(val > 0.1 for val in emitted)
    assert emitted[-1] == 0.0
    pipeline.stop()


def test_voice_controller_accepts_amplitude_callback():
    cb = MagicMock()
    vc = VoiceController(chat_handler=lambda _t: "", load_whisper=False, on_amplitude=cb)
    assert vc.on_amplitude is cb


def test_ui_preferences_store_roundtrip_clamp_and_reset(tmp_path):
    store = UIPreferencesStore(storage_path=tmp_path / "ui_prefs.json")
    defaults = store.load()
    assert defaults.x is None
    assert defaults.y is None
    assert defaults.size == 80
    assert defaults.opacity == 1.0

    saved = store.save(OrbPreferences(x=150, y=220, size=999, opacity=9.0))
    assert saved.size == 140
    assert saved.opacity == 1.0

    reloaded = store.load()
    assert reloaded == OrbPreferences(x=150, y=220, size=140, opacity=1.0)

    reset_prefs = store.reset()
    assert reset_prefs == OrbPreferences(x=None, y=None, size=80, opacity=1.0)


def test_orb_applies_persisted_layout_and_receives_voice_amplitude(qapp, tmp_path):
    store = UIPreferencesStore(storage_path=tmp_path / "orb_prefs.json")
    store.save(OrbPreferences(x=120, y=130, size=104, opacity=0.75))

    bridge = _make_isolated_bridge(tmp_path)
    orb = NiraFloatingOrb(bridge=bridge, preferences=store)
    orb.show()

    assert orb.width() == 104
    assert orb.height() == 104
    assert abs(orb.windowOpacity() - 0.75) < 0.05

    orb.toggle_chat_window()
    assert orb.chat_window is not None
    orb.chat_window.voice_amplitude_changed.emit(0.62)
    qapp.processEvents()
    assert abs(orb._voice_amplitude - 0.62) < 1e-6

    orb.set_state("speaking")
    orb.update_animation()
    orb.repaint()
    qapp.processEvents()

    reset = orb.reset_preferences()
    assert reset.size == 80
    assert orb.width() == 80

    orb.close()


def test_bridge_control_center_snapshot_and_safe_actions(tmp_path):
    bridge = _make_isolated_bridge(tmp_path)
    core = bridge.core

    # Populate goal + plan, memory, evolution version
    goal = core.add_goal("Inspect telemetry panel", priority=8)
    plan = Plan(
        goal_id=goal.goal_id,
        steps=[PlanStep(description="Check state store"), PlanStep(description="Summarize metrics")],
        status="pending",
    )
    goal.active_plan = plan
    core.memory.remember("Phase 15 dashboard preference", memory_type="preference", importance=0.9)
    core.evolution_engine.version_registry.record(
        VersionEntry(
            version="0.1.1",
            experiment_id="exp-p15",
            capability_name="hud_telemetry",
            reason="Test record",
            changed_files=["ui/control_center.py"],
            tests_passed=True,
            dependencies=[],
            security_review="approved",
            checkpoint_dir="",
            status="deployed",
        )
    )

    snap = bridge.get_control_center_snapshot()
    assert snap["telemetry"]["app_version"]
    assert snap["telemetry"]["safe_mode"] is False
    assert len(snap["goals"]) == 1
    assert len(snap["goals"][0]["plan"]["steps"]) == 2
    assert any("Phase 15 dashboard" in m["content"] for m in snap["intelligence"]["memories"])
    assert len(snap["evolution"]["versions"]) == 1

    # Memory search
    found = bridge.search_memories("dashboard")
    assert len(found) >= 1

    # Perception request MUST pass through ToolExecutor -> ApprovalManager (sensitive policy)
    req_res = bridge.request_perception_access("screen", duration_seconds=120)
    assert req_res["waiting_for_approval"] is True
    assert req_res["approval_request_id"]
    assert core.perception_status()["screen"]["active"] is False

    app_res = bridge.approve_action(req_res["approval_request_id"])
    assert app_res["success"] is True
    assert core.perception_status()["screen"]["active"] is True

    rev_res = bridge.revoke_perception_access("screen")
    assert rev_res["success"] is True
    assert core.perception_status()["screen"]["active"] is False

    # Safe Mode locks autonomy level to manual and blocks evolution rollback
    safe_res = bridge.toggle_safe_mode(True, reason="Test safe toggle")
    assert safe_res["success"] is True
    assert core.guardian.safe_mode is True
    assert core.get_autonomy_level() == "manual"

    denied_auto = bridge.set_autonomy_level("autonomous")
    assert denied_auto["success"] is False

    blocked_rb = bridge.rollback_evolution_version("0.1.1")
    assert blocked_rb["success"] is False

    bridge.toggle_safe_mode(False)
    assert core.guardian.safe_mode is False

    # Cancel goal & backup databases
    cancel_res = bridge.cancel_goal(goal.goal_id)
    assert cancel_res["success"] is True
    assert core.runtime.goals.get_goal(goal.goal_id).status == "cancelled"

    with patch.object(core.state_store, "backup", return_value=tmp_path / "state.bak"), patch.object(
        core.memory_store, "backup", return_value=tmp_path / "mem.bak"
    ):
        bak_res = bridge.trigger_database_backup()
        assert bak_res["success"] is True


def test_control_center_window_renders_tabs_and_persists_hud_sliders(qapp, tmp_path):
    store = UIPreferencesStore(storage_path=tmp_path / "cc_orb_prefs.json")
    bridge = _make_isolated_bridge(tmp_path)
    bridge.core.memory.remember("Keep backups verified", memory_type="fact", importance=0.8)
    bridge.core.add_goal("Verify Control Center tabs", priority=6)

    orb = NiraFloatingOrb(bridge=bridge, preferences=store)
    cc = NiraControlCenterWindow(bridge=bridge, orb=orb, preferences_store=store)
    cc.show()

    assert cc.tabs.count() == 4
    assert "Verify Control Center tabs" in cc.goals_display.toPlainText()
    assert "Keep backups verified" in cc.memories_display.toPlainText()

    # Memory search filter
    cc.memory_search_input.setText("backups")
    cc._on_search_memories()
    assert "Keep backups verified" in cc.memories_display.toPlainText()

    # HUD sliders update orb and persist preferences
    cc.size_slider.setValue(112)
    cc.opacity_slider.setValue(65)
    assert orb.width() == 112
    assert abs(orb.windowOpacity() - 0.65) < 0.05

    loaded = store.load()
    assert loaded.size == 112
    assert loaded.opacity == 0.65

    # Reset HUD layout restores defaults
    cc._on_reset_orb_layout()
    assert orb.width() == 80
    assert cc.size_slider.value() == 80
    assert cc.opacity_slider.value() == 100

    # Chat console [CTRL] button opens control center via signal when linked to orb
    orb.toggle_chat_window()
    assert orb.chat_window is not None
    orb.chat_window.ctrl_btn.click()
    assert orb.control_center is not None
    assert orb.control_center.isVisible()

    cc.close()
    orb.close()


def test_control_center_async_worker_and_standalone_chat_toggle(qapp, tmp_path):
    store = UIPreferencesStore(storage_path=tmp_path / "standalone_prefs.json")
    bridge = _make_isolated_bridge(tmp_path)

    chat = NiraChatWindow(bridge)
    chat.open_control_center()
    assert chat.control_center is not None
    assert chat.control_center.isVisible()

    # Override store on standalone control center cleanly
    chat.control_center.preferences_store = store

    # Run async worker for Safe Mode toggle off the Qt main thread
    chat.control_center._on_toggle_safe_mode()
    deadline = time.monotonic() + 3.0
    while chat.control_center.action_worker is not None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.02)
    qapp.processEvents()

    assert bridge.core.guardian.safe_mode is True
    assert "SAFE MODE" in chat.control_center.header_status_label.text()

    # Confirm Emergency Stop async worker with mocked QMessageBox confirmation
    with patch("ui.control_center.QMessageBox.question") as mock_q:
        from PyQt6.QtWidgets import QMessageBox

        mock_q.return_value = QMessageBox.StandardButton.Yes
        chat.control_center._on_emergency_stop()
        deadline = time.monotonic() + 3.0
        while chat.control_center.action_worker is not None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.02)
        qapp.processEvents()

    assert bridge.core.guardian.emergency_stop_triggered is True
    assert "EMERGENCY STOP" in chat.control_center.header_status_label.text()

    chat.close()
    assert not chat.control_center.isVisible()


def test_control_center_audit_rendering_and_core_stop_closes_browser(qapp, tmp_path):
    bridge = _make_isolated_bridge(tmp_path)
    bridge.execute_tool("generate_hash", data="audit_check", algorithm="sha256")

    cc = NiraControlCenterWindow(bridge=bridge)
    audit_text = cc.audit_display.toPlainText()
    assert "generate_hash" in audit_text
    assert "OK" in audit_text
    cc.close()

    bridge.core.browser_controller._browser = MagicMock()
    with patch.object(bridge.core.browser_controller, "close") as mock_close:
        bridge.core.stop()
        assert mock_close.called
