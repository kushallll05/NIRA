"""Comprehensive tests for Phase 16: Offline Wake Word & Biometric Speaker Verification."""

from __future__ import annotations

from unittest.mock import MagicMock, patch
import numpy as np
from PyQt6.QtWidgets import QApplication
import pytest

from cognition.model import LanguageModel
from core.bridge import NiraCoreBridge
from core.events.types import (
    LISTENING_STARTED,
    LISTENING_STOPPED,
    SECURITY_DENIED,
    VOICE_AUTH_FAILED,
    VOICE_AUTH_VERIFIED,
    VOICE_PROFILE_ENROLLED,
    WAKE_WORD_DETECTED,
)
from core.nira import NiraCore
from memory.store import MemoryStore
from security.authentication.speaker import SpeakerVerifier
from tools.base import Tool
from tools.result import ToolResult
from ui.chat_window import NiraChatWindow
from ui.control_center import NiraControlCenterWindow
from voice.controller import VoiceController
from voice.wake_word import WakeWordDetector, WakeWordSession


def _synth_voice(
    f0: float,
    formants: tuple[float, float, float],
    duration: float = 0.85,
    amplitude: float = 0.45,
    sample_rate: int = 16000,
    phase_shift: float = 0.0,
) -> np.ndarray:
    """Create distinct voiced speech-like harmonic formant signals for speaker tests."""
    t = np.linspace(0.0, duration, int(sample_rate * duration), endpoint=False, dtype=np.float32)
    # Slow prosody envelope + harmonic stack filtered through vocal-tract formant resonances
    envelope = (0.6 + 0.4 * np.sin(2.0 * np.pi * 2.5 * t + phase_shift)).astype(np.float32)
    sig = np.zeros_like(t)
    for k in range(1, 22):
        freq = f0 * k
        if freq > 7200.0:
            break
        gain = sum(np.exp(-0.5 * ((freq - fm) / (120.0 + 0.1 * fm)) ** 2) for fm in formants)
        sig += (gain / k ** 0.35) * np.sin(2.0 * np.pi * freq * t + (k * 0.25 + phase_shift))
    sig = sig * envelope
    peak = float(np.max(np.abs(sig)))
    if peak > 0:
        sig = (sig / peak) * amplitude
    return sig.astype(np.float32)


def _primary_speaker_audio(duration: float = 0.85, amplitude: float = 0.45, phase: float = 0.0) -> np.ndarray:
    # Deep resonant vocal tract (f0=115 Hz, formants ~450/1250/2450 Hz)
    return _synth_voice(115.0, (450.0, 1250.0, 2450.0), duration=duration, amplitude=amplitude, phase_shift=phase)


def _impostor_speaker_audio(duration: float = 0.85, amplitude: float = 0.45) -> np.ndarray:
    # Distinct higher-pitched / shifted vocal tract (f0=245 Hz, formants ~720/2100/3300 Hz)
    return _synth_voice(245.0, (720.0, 2100.0, 3300.0), duration=duration, amplitude=amplitude, phase_shift=0.7)


class _DummyControlledTool(Tool):
    name = "test.protected_action"
    description = "Protected controlled tool."
    risk_level = "controlled"

    def execute(self, arguments):
        return ToolResult(success=True, tool_name=self.name, verified=True, data=arguments, message="Executed protected.")


class _FakeActionModel(LanguageModel):
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "Hello from Nira."


# --- 1. Biometric Speaker Verification Tests ---


def test_speaker_verifier_enrollment_verification_and_impostor_rejection(tmp_path):
    profile_file = tmp_path / "voice_profile.json"
    verifier = SpeakerVerifier(storage_path=profile_file)
    assert verifier.is_enrolled is False

    # Bad quality recordings fail enrollment safely
    too_short = _primary_speaker_audio(duration=0.05)
    bad_enroll = verifier.enroll([too_short], speaker_name="Kushal")
    assert bad_enroll.authenticated is False
    assert bad_enroll.quality_ok is False
    assert verifier.is_enrolled is False

    # Clean enrollment succeeds and persists
    s1 = _primary_speaker_audio(amplitude=0.30, phase=0.0)
    s2 = _primary_speaker_audio(amplitude=0.70, phase=0.5)
    ok_enroll = verifier.enroll([s1, s2], speaker_name="Kushal")
    assert ok_enroll.authenticated is True
    assert verifier.is_enrolled is True
    assert verifier.profile.sample_count == 2

    # Same speaker with different volume verifies cleanly
    probe_same = _primary_speaker_audio(amplitude=0.18, phase=1.1)
    reloaded = SpeakerVerifier(storage_path=profile_file)
    same_res = reloaded.verify(probe_same)
    assert same_res.authenticated is True
    assert same_res.confidence >= reloaded.verify_threshold

    # Distinct impostor speaker fails verification
    impostor_res = reloaded.verify(_impostor_speaker_audio())
    assert impostor_res.authenticated is False
    assert impostor_res.confidence < reloaded.verify_threshold
    assert impostor_res.adapted is False


def test_speaker_profile_never_overwritten_or_adapted_by_bad_recordings(tmp_path):
    verifier = SpeakerVerifier(
        storage_path=tmp_path / "voice_profile.json",
        verify_threshold=0.80,
        adapt_threshold=0.92,
    )
    enrolled_sample = _primary_speaker_audio(phase=0.2)
    verifier.enroll([enrolled_sample], speaker_name="Kushal")
    original_embedding = list(verifier.profile.embedding)
    original_count = verifier.profile.sample_count

    # Silence / too quiet recording must NOT alter or adapt profile
    quiet = np.zeros(16000, dtype=np.float32)
    res_quiet = verifier.verify(quiet)
    assert res_quiet.authenticated is False
    assert res_quiet.adapted is False
    assert verifier.profile.embedding == original_embedding
    assert verifier.profile.sample_count == original_count

    # Failed enrollment with silent audio must preserve existing trusted profile
    bad_re_enroll = verifier.enroll([quiet], speaker_name="Attacker")
    assert bad_re_enroll.authenticated is False
    assert verifier.profile.speaker_name == "Kushal"
    assert verifier.profile.embedding == original_embedding

    # High-confidence match adapts slowly ONLY when threshold & frame requirements pass
    high_conf_sample = _primary_speaker_audio(duration=1.0, amplitude=0.55, phase=0.2)
    res_high = verifier.verify(high_conf_sample, adapt=True)
    assert res_high.authenticated is True
    assert res_high.confidence >= 0.92
    assert res_high.adapted is True
    assert verifier.profile.sample_count == original_count + 1


def test_speaker_verifier_rate_limit_lockout_and_clear(tmp_path):
    verifier = SpeakerVerifier(
        storage_path=tmp_path / "voice_lock.json",
        max_attempts=3,
        lockout_duration_seconds=60.0,
    )
    verifier.enroll([_primary_speaker_audio()])

    impostor = _impostor_speaker_audio()
    for _ in range(2):
        res = verifier.verify(impostor)
        assert res.authenticated is False
        assert res.locked_out is False

    third = verifier.verify(impostor)
    assert third.authenticated is False
    assert third.locked_out is True
    assert third.remaining_lockout_seconds > 0

    # Even the real owner is blocked while locked out until lockout reset / PIN fallback
    during_lockout = verifier.verify(_primary_speaker_audio())
    assert during_lockout.authenticated is False
    assert during_lockout.locked_out is True

    verifier.reset_lockout()
    recovered = verifier.verify(_primary_speaker_audio())
    assert recovered.authenticated is True
    assert verifier.clear_profile() is True
    assert verifier.is_enrolled is False


# --- 2. Offline Wake Word & Standby Loop Tests ---


def test_wake_word_standby_ignores_normal_speech_and_deactivates_on_sleep_or_timeout():
    from core.events.bus import EventBus

    now = [100.0]
    transcripts = iter(["what is the weather today", "Hey Nira, open YouTube", "continue"])
    bus = EventBus()
    published = []
    for name in (WAKE_WORD_DETECTED, LISTENING_STARTED, LISTENING_STOPPED):
        bus.subscribe(name, lambda e: published.append(e.name))

    detector = WakeWordDetector(
        transcriber=lambda _audio, _sr: next(transcripts, ""),
    )
    session = WakeWordSession(
        detector=detector,
        idle_timeout_seconds=15.0,
        events=bus,
        time_fn=lambda: now[0],
    )

    speech_wave = _primary_speaker_audio()

    # 1. Whisper/silence below RMS threshold is skipped before transcriber is even called
    quiet_res = session.process_standby_audio(np.zeros(8000, dtype=np.float32))
    assert quiet_res.detected is False
    assert quiet_res.source == "vad"
    assert session.is_active is False

    # 2. Normal speech without wake phrase is ignored while idle
    ambient = session.process_standby_audio(speech_wave)
    assert ambient.detected is False
    assert ambient.ignored is True
    assert session.is_active is False

    # 3. Explicit wake phrase activates session and extracts trailing command
    woke = session.process_standby_audio(speech_wave)
    assert woke.detected is True
    assert woke.trailing_command == "open YouTube"
    assert session.is_active is True
    assert WAKE_WORD_DETECTED in published
    assert LISTENING_STARTED in published

    # 4. Normal conversation continues while active before timeout
    now[0] += 5.0
    returned, _ = session.check_active_transition("tell me the latest news")
    assert returned is False
    assert session.is_active is True

    # 5. 'Stop listening' immediately returns to standby
    returned_sleep, reason_sleep = session.check_active_transition("okay stop listening now")
    assert returned_sleep is True
    assert reason_sleep == "sleep_phrase"
    assert session.is_active is False
    assert LISTENING_STOPPED in published

    # 6. Reactivating and waiting beyond idle_timeout_seconds triggers timeout return to idle
    session.activate("hey nira")
    assert session.is_active is True
    now[0] += 16.0
    returned_timeout, reason_timeout = session.check_active_transition("")
    assert returned_timeout is True
    assert reason_timeout == "timeout"
    assert session.is_active is False


def test_voice_controller_hands_free_loop_ignores_idle_wakes_talks_and_sleeps():
    handled_inputs = []
    spoken_replies = []

    def fake_handler(text, audio=None):
        handled_inputs.append((text, audio is not None))
        return f"Handled: {text}"

    vc = VoiceController(chat_handler=fake_handler, load_whisper=False)
    vc.speaker = MagicMock()
    vc.speak = lambda txt: spoken_replies.append(txt)

    wave_ok = _primary_speaker_audio()
    # Cycles: (1) idle chatter -> ignored; (2) "Hey Nira, check status" -> handled;
    # (3) active follow-up "tell me a joke" -> handled; (4) "stop listening" -> standby!
    recordings = iter([wave_ok, wave_ok, wave_ok, wave_ok])
    transcriptions = iter([
        "random background chatter",
        "Hey Nira check status",
        "tell me a joke",
        "stop listening",
    ])
    vc._record_audio = lambda: next(recordings, None)
    vc.transcribe_audio = lambda audio, sample_rate=16000: next(transcriptions, "")

    detector = WakeWordDetector(transcriber=vc.transcribe_audio)
    session = WakeWordSession(detector=detector, idle_timeout_seconds=30.0)

    vc.run_hands_free(max_cycles=4, session=session)

    assert len(handled_inputs) == 2
    assert handled_inputs[0] == ("check status", True)
    assert handled_inputs[1] == ("tell me a joke", True)
    assert any("Handled: check status" in s for s in spoken_replies)
    assert "Standing by." in spoken_replies
    assert session.is_active is False


# --- 3. NiraCore Security Enforcement, PIN Fallback & Control Center Integration ---


def test_nira_core_voice_auth_failure_blocks_protected_actions_and_pin_unlocks(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "voice_sec.db"))
    nira = NiraCore(model=_FakeActionModel(), memory_store=store)
    nira.tool_registry.register(_DummyControlledTool())
    nira.vault.authenticator.setup_pin("4321")

    events_seen = []
    for ev in (VOICE_PROFILE_ENROLLED, VOICE_AUTH_VERIFIED, VOICE_AUTH_FAILED, SECURITY_DENIED):
        nira.events.subscribe(ev, lambda e: events_seen.append(e.name))

    # Enroll primary speaker
    enroll_res = nira.enroll_speaker_voice([_primary_speaker_audio()], speaker_name="Kushal")
    assert enroll_res.authenticated is True
    assert VOICE_PROFILE_ENROLLED in events_seen

    # Text chat remains usable as normal; now test unauthenticated voice turn blocking protected tools
    impostor_audio = _impostor_speaker_audio()

    # Simulate protected action requested during an unverified voice turn
    with patch.object(nira.cognitive_engine, "understand_intent") as mock_intent:
        from cognition.intent import Intent

        mock_intent.return_value = Intent(
            name="action",
            requires_action=True,
            goal_title="Run protected tool",
            action_type="test",
            extracted_target="protected",
        )

        # Let tool execution fail cleanly during the voice turn
        blocked_res_holder = {}

        def intercept_respond(user_input, goal):
            blocked_res_holder["direct"] = nira.tool_executor.execute("test.protected_action", {"x": 1})
            return "Voice authentication failed."

        with patch.object(nira, "_respond_to_action", side_effect=intercept_respond):
            reply = nira.process_voice_command("run protected action", audio=impostor_audio)

    assert "Voice authentication failed" in reply
    assert VOICE_AUTH_FAILED in events_seen
    assert SECURITY_DENIED in events_seen
    assert blocked_res_holder["direct"].success is False
    assert blocked_res_holder["direct"].data["authorization_status"] == "voice_auth_failed"

    # Wake word detector passing CANNOT satisfy speaker verification
    detector = WakeWordDetector(transcriber=lambda _a, _sr: "Hey Nira")
    assert detector.detect_wake_in_text("Hey Nira")[0] is True
    assert nira.voice_identity_status()["last_authenticated"] is False

    # Wrong PIN does not unlock; correct master PIN fallback unlocks protected actions
    assert nira.unlock_voice_pin_fallback("0000") is False
    assert nira.unlock_voice_pin_fallback("4321") is True
    assert nira.voice_identity_status()["pin_session_authenticated"] is True

    # Now verified via PIN fallback, voice turn succeeds on protected tools
    allowed_holder = {}
    with patch.object(nira.cognitive_engine, "understand_intent") as mock_intent:
        from cognition.intent import Intent

        mock_intent.return_value = Intent(
            name="action",
            requires_action=True,
            goal_title="Run protected tool",
            action_type="test",
            extracted_target="protected",
        )

        def intercept_allowed(user_input, goal):
            allowed_holder["direct"] = nira.tool_executor.execute("test.protected_action", {"x": 2})
            return "Executed."

        with patch.object(nira, "_respond_to_action", side_effect=intercept_allowed):
            reply_ok = nira.process_voice_command("run protected action", audio=impostor_audio)

    assert reply_ok == "Executed."
    assert allowed_holder["direct"].success is True
    assert allowed_holder["direct"].verified is True

    # Valid primary speaker also unlocks cleanly after PIN session clears
    nira.voice_auth_session.invalidate()
    ver_owner = nira.verify_speaker_voice(_primary_speaker_audio(phase=0.1))
    assert ver_owner.authenticated is True


def test_control_center_voice_identity_panel_and_pin_fallback(tmp_path):
    app = QApplication.instance() or QApplication([])
    store = MemoryStore(database_path=str(tmp_path / "cc_voice.db"))
    core = NiraCore(model=_FakeActionModel(), memory_store=store)
    core.vault.authenticator.setup_pin("5678")
    core.enroll_speaker_voice([_primary_speaker_audio()], speaker_name="Kushal")
    bridge = NiraCoreBridge(core=core)

    snap = bridge.get_control_center_snapshot()
    assert snap["security"]["voice_identity"]["enrolled"] is True
    assert snap["security"]["voice_identity"]["speaker_name"] == "Kushal"

    cc = NiraControlCenterWindow(bridge=bridge)
    assert "Kushal" in cc.voice_identity_label.text()
    assert cc.clear_voice_btn.isEnabled() is True

    # Unlock via PIN fallback from bridge
    bad_pin = bridge.unlock_voice_pin_fallback("1111")
    assert bad_pin["success"] is False
    good_pin = bridge.unlock_voice_pin_fallback("5678")
    assert good_pin["success"] is True

    cc.refresh_all()
    assert "PIN SESSION: ACTIVE" in cc.voice_identity_label.text()

    # Clear voice profile via bridge
    cleared = bridge.clear_speaker_voice()
    assert cleared["success"] is True
    cc.refresh_all()
    assert "ENROLLED: NO" in cc.voice_identity_label.text()
    assert cc.clear_voice_btn.isEnabled() is False
    cc.close()
    app.processEvents()


def test_async_runtime_internal_loop_enforces_unauthenticated_voice_goal_block(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "async_voice_sec.db"))
    nira = NiraCore(model=_FakeActionModel(), memory_store=store)
    nira.tool_registry.register(_DummyControlledTool())
    nira.enroll_speaker_voice([_primary_speaker_audio()], speaker_name="Kushal")

    # Simulate an unauthenticated voice goal queued into runtime without unlocking
    from autonomy.planning import Plan, PlanStep
    from tools.action import Action

    goal = nira.add_goal("Protected async task", description="run protected tool", priority=8)
    step = PlanStep(description="Execute controlled tool")
    step.attach_action(Action(tool_name="test.protected_action", arguments={"x": 9}))
    goal.active_plan = Plan(goal_id=goal.goal_id, steps=[step], status="pending")
    nira._unauthenticated_voice_goals[goal.goal_id] = "Impostor speaker rejected"

    cycle = nira.runtime.internal_loop.run_cycle()
    assert cycle.execution_result is not None
    assert cycle.execution_result.success is False
    assert cycle.execution_result.last_result.data["authorization_status"] == "voice_auth_failed"
    assert nira.runtime.internal_loop._current_executing_goal_id is None


def test_chat_window_mic_button_capture_and_streaming_voice_auth(tmp_path):
    app = QApplication.instance() or QApplication([])
    store = MemoryStore(database_path=str(tmp_path / "chat_mic.db"))
    nira = NiraCore(model=_FakeActionModel(), memory_store=store)
    nira.tool_registry.register(_DummyControlledTool())
    nira.enroll_speaker_voice([_primary_speaker_audio()], speaker_name="Kushal")
    bridge = NiraCoreBridge(core=nira)

    window = NiraChatWindow(bridge)
    assert window.mic_btn.text() == "MIC"
    assert window.wake_btn.text() == "WAKE: OFF"

    # Mock lazy Whisper initialization & mic capture with owner voice
    owner_audio = _primary_speaker_audio(phase=0.3)
    ensure_calls = []

    def fake_ensure():
        ensure_calls.append(True)
        window.speech_controller.model = MagicMock()
        return window.speech_controller.model

    window.speech_controller.ensure_whisper_loaded = fake_ensure
    window.speech_controller.listen_once_with_audio = lambda: ("hello from my mic", owner_audio)
    # Prevent actual network Edge-TTS calls in ConcurrentSpeechPipeline during headless test
    window.speech_controller.synthesize_chunk = lambda _txt: np.zeros(240, dtype=np.int16)

    window.toggle_mic_capture()
    deadline = 50
    while (window.mic_worker is not None or window.worker is not None) and deadline > 0:
        app.processEvents()
        app.thread().msleep(30)
        deadline -= 1
    app.processEvents()

    assert len(ensure_calls) == 1
    html = window.chat_display.toHtml()
    assert "hello from my mic" in html
    assert "Hello from Nira." in html
    assert nira.voice_identity_status()["last_authenticated"] is True
    assert window.mic_btn.text() == "MIC"
    assert window.mic_btn.isEnabled() is True

    # Test empty mic recording recovery & error handling cleanly reset state
    window._handle_mic_captured("", None, "No microphone detected")
    assert window.bridge.current_state == "idle"
    assert "Voice input error: No microphone detected" in window.chat_display.toHtml()

    if window.speech_pipeline is not None:
        window.speech_pipeline.stop()
    window.close()
    app.processEvents()


def test_chat_window_wake_button_standby_toggle_and_command_dispatch(tmp_path):
    app = QApplication.instance() or QApplication([])
    store = MemoryStore(database_path=str(tmp_path / "chat_wake.db"))
    nira = NiraCore(model=_FakeActionModel(), memory_store=store)
    bridge = NiraCoreBridge(core=nira)
    window = NiraChatWindow(bridge)

    wave_ok = _primary_speaker_audio()
    transcriptions = iter(["Hey Nira what time is it"])
    window.speech_controller.model = MagicMock()
    window.speech_controller.transcribe_audio = lambda _a, sample_rate=16000: next(transcriptions, "")
    window.speech_controller.synthesize_chunk = lambda _txt: np.zeros(240, dtype=np.int16)

    calls = [0]

    def fake_record():
        calls[0] += 1
        if calls[0] == 1:
            return wave_ok
        window.speech_controller.stop_event.wait(0.2)
        return None

    window.speech_controller._record_audio = fake_record

    window.wake_btn.setChecked(True)
    window.toggle_wake_mode(True)
    assert window.wake_btn.text() == "WAKE: ON"

    deadline = 60
    while "what time is it" not in window.chat_display.toHtml() and deadline > 0:
        app.processEvents()
        app.thread().msleep(30)
        deadline -= 1

    # Wait briefly for reply completion
    deadline = 50
    while window.worker is not None and deadline > 0:
        app.processEvents()
        app.thread().msleep(30)
        deadline -= 1
    app.processEvents()

    assert "what time is it" in window.chat_display.toHtml()
    window.wake_btn.setChecked(False)
    window.toggle_wake_mode(False)
    assert window.wake_btn.text() == "WAKE: OFF"
    assert window.wake_worker is None

    if window.speech_pipeline is not None:
        window.speech_pipeline.stop()
    window.close()
    app.processEvents()
