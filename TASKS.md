# NIRA Project Tasks & Build Backlog

Synced with [`PRD.md`](file:///k:/VS%20codes'/NIRA/PRD.md) and verified repository state.

---

## Build Phases Overview

- [x] **Phase 0 — Development Foundation**: Python 3.11.9 venv, Git repo, project layout, `requirements.txt`.
- [x] **Phase 1 — Nira Core**: `NiraIdentity`, `NiraState`, `StateStore`, `EventBus`, `NiraRuntime`, `NiraCore`.
- [x] **Phase 2 — Local AI**: `LanguageModel`, `OllamaModel`, `OpenAIModel`, `ModelManager` (local + fallback/external routing).
- [x] **Phase 3 — Conversation**: `ConversationManager`, session focus/topic tracking, `CognitiveEngine`, streaming & typo/alias normalization.
- [x] **Phase 4 — Memory**: SQLite `MemoryStore`, `SemanticMemoryStore`, `MemoryRetriever`, `MemoryFormation`, credential/alias persistence.
- [x] **Phase 5 — Frontend Foundation**: `NiraFloatingOrb`, `NiraChatWindow`, `NiraCoreBridge`, state-reactive HUD & Orb.
- [x] **Phase 6 — Voice**: `VoiceController` (Faster-Whisper STT, Edge TTS + `pyttsx3` fallback), `ConcurrentSpeechPipeline`.
- [x] **Phase 7 — Authentication & Security**: `PinAuthenticator`, `AuthSession`, `SecureVault`, `AuthorizationEngine`, `ApprovalManager`.
- [x] **Phase 8 — Tools**: 58 tools registered across Browser (Playwright), Desktop (Win32), Files/Documents, Web Intelligence, Vault, Learning, and Hash/Crypto.
- [x] **Phase 9 — Autonomous Core**: `GoalManager`, `NiraInternalLoop`, `PlanningEngine`, `ActionResolver`, `PlanExecutor`, `ActionRunner`, `EvaluationEngine`, `RecoveryEngine`.
- [x] **Phase 10 — Initiative Engine**: `AutonomyController`, `OpportunityDetector`, `PriorityScheduler`, `ProactiveSuggester`, `InitiativeEngine`.
- [x] **Phase 11 — Learning**: Web Learning + multi-provider Web Intelligence (Tavily credit tracker + zero-credential fallbacks), Demonstration Learning (record/extract/replay workflows), and Experience Memory (`ExperienceJournal`, `ExperienceReflector`).
- [x] **Phase 12 — Multimodal Perception**: `PerceptionPermissionGate` (OFF by default, auto-expiring), `ScreenPerception` (GDI capture + WinRT/Tesseract/Win32 OCR + `TrustBoundary`), `CameraPerception`, 6 `perception.*` tools, Orb/Chat active indicators.
- [x] **Phase 13 — Guardian**: `NiraGuardian`, `HealthMonitor`, `IntegrityChecker`, `RecoveryCoordinator`, `SelfRepairManager`, `UpdateManager`, `GuardianSupervisor` (external watchdog + crash-loop `--safe-mode`), `GuardianUIBridge`, HTTP server (`ui/server.py`).
- [x] **Phase 14 — Evolution Engine**: `EvolutionEngine`, `SandboxWorkspace`, `SandboxTestRunner`, `VersionRegistry`, static + `EvolutionGuard` checks, health-check auto-rollback.
- [x] **Phase 15 — Advanced Frontend**: Unified 4-tab Desktop Control Center (`NiraControlCenterWindow`), live TTS PCM RMS amplitude binding (`voice/pipeline.py` -> `NiraFloatingOrb`), richer 3D/depth orb visuals, and persisted orb layout (`UIPreferencesStore`).
- [x] **Phase 16 — Voice Identity & Wake Word**: Offline `"Hey Nira"` standby wake-word session (`WakeWordDetector`, `WakeWordSession`, `"stop listening"` / inactivity timeout), MFCC biometric `SpeakerVerifier` separate from Whisper STT (`security/authentication/speaker.py`), `ToolExecutor.voice_auth_check` gating + PIN fallback (`AuthSession`), `voice/run_voice.py --hands-free` / `--wake-word`, Chat Screen `[MIC]` push-to-talk & `[WAKE]` standby buttons ([ui/chat_window.py](file:///k:/VS%20codes'/NIRA/ui/chat_window.py)), and Control Center Voice Identity panel.
- [x] **Phase 17 — Multimodal VLM Vision Connector**: Local-first Ollama / optional OpenAI vision connector (`perception/vision.py`: `VisionConnector`), multimodal `generate_with_images()` across `OllamaModel`, `OpenAIModel`, and `ModelManager`, `ScreenPerception` VLM + OCR fusion w/ fallback, `CameraPerception.analyze_frame()` + `perception.analyze_camera`, `TrustBoundary.sanitize_external_text()`, unified intent/tool routing (`perception/routing.py`), and Control Center VLM telemetry.

---

## Current Sprint / Pending Commits (Immediate)

- [x] **Commit web/cognition chrome-hijack fix & initial docs**: Committed in `bdea332`.
- [x] **Commit Phase 15 Advanced Frontend**: Committed in `4bf6af4`.
- [x] **Reconcile root `VERSION` vs `NiraIdentity.version`**: `read_app_version()` in [core/identity/identity.py](file:///k:/VS%20codes'/NIRA/core/identity/identity.py) reads `VERSION` (`1.6.0`) directly and is shared by [core/bridge.py](file:///k:/VS%20codes'/NIRA/core/bridge.py).
- [x] **Commit Host Readiness, Fault Fixes & Phase 16 core**: Committed in `4ca1eaa`.
- [x] **Commit Chat Screen Mic & Wake UI**: Committed in `92e496b`.
- [ ] **Commit Phase 17 Multimodal VLM Vision Connector**: Stage and commit [cognition/model.py](file:///k:/VS%20codes'/NIRA/cognition/model.py), [cognition/ollama.py](file:///k:/VS%20codes'/NIRA/cognition/ollama.py), [cognition/openai_model.py](file:///k:/VS%20codes'/NIRA/cognition/openai_model.py), [cognition/model_manager.py](file:///k:/VS%20codes'/NIRA/cognition/model_manager.py), [cognition/engine.py](file:///k:/VS%20codes'/NIRA/cognition/engine.py), [cognition/tool_selector.py](file:///k:/VS%20codes'/NIRA/cognition/tool_selector.py), [autonomy/action_resolver.py](file:///k:/VS%20codes'/NIRA/autonomy/action_resolver.py), [autonomy/planning.py](file:///k:/VS%20codes'/NIRA/autonomy/planning.py), [guardian/boundary/trust.py](file:///k:/VS%20codes'/NIRA/guardian/boundary/trust.py), [perception/vision.py](file:///k:/VS%20codes'/NIRA/perception/vision.py), [perception/routing.py](file:///k:/VS%20codes'/NIRA/perception/routing.py), [perception/screen.py](file:///k:/VS%20codes'/NIRA/perception/screen.py), [perception/camera.py](file:///k:/VS%20codes'/NIRA/perception/camera.py), [perception/__init__.py](file:///k:/VS%20codes'/NIRA/perception/__init__.py), `tools/perception/`, [core/events/types.py](file:///k:/VS%20codes'/NIRA/core/events/types.py), [core/nira.py](file:///k:/VS%20codes'/NIRA/core/nira.py), [ui/control_center.py](file:///k:/VS%20codes'/NIRA/ui/control_center.py), [`.env.example`](file:///k:/VS%20codes'/NIRA/.env.example), [tests/test_phase17_vision_connector.py](file:///k:/VS%20codes'/NIRA/tests/test_phase17_vision_connector.py), and synced docs.

---

## P0 Backlog (Required for v1.0 Live Acceptance)

- [x] **Execute live Playwright integration suite outside sandbox**: Verified `tests/test_browser_*_integration.py`, `test_browser_history.py`, `test_browser_tab_list.py`, and `test_browser_tabs.py` on Windows host with live Chrome (`8 passed` across the 7 browser integration files).
- [x] **Execute Guardian HTTP server tests outside sandbox**: Verified all 6 tests in [tests/test_guardian_ui_server.py](file:///k:/VS%20codes'/NIRA/tests/test_guardian_ui_server.py) on Windows host (`6 passed`; combined host integration run: `14 passed in 26.80s`).
- [ ] **Complete manual live desktop acceptance checklist (Release Criteria Section 7 and UC-01..UC-09 in PRD.md)**:
  - [ ] Verify repeated `Open YouTube` reuse and YouTube search routing in live Chrome.
  - [ ] Verify compound command execution order (`open X and search Y`).
  - [ ] Verify voice command roundtrip and Emma Edge TTS playback without UI lag via `scripts/diagnose_emma.py`.
  - [ ] Verify `perception.grant_access` approval flow and live screen OCR on desktop UI.
  - [ ] Verify external `python -m guardian.supervisor` crash restart and `--safe-mode` escalation.

---

## P1 Backlog — Phase 15 (Advanced Frontend — Implemented)

- [x] **Drive `NiraFloatingOrb.set_voice_amplitude()` from live audio**: Implemented `calculate_normalized_rms()` in `voice/pipeline.py` (with `ConcurrentSpeechPipeline.amplitude_changed` and `VoiceController(..., on_amplitude=...)`) routed through `NiraChatWindow.voice_amplitude_changed` to modulate `NiraFloatingOrb` aura/waveform halos smoothly during speech.
- [x] **Persist orb geometry & visual preferences**: Added `UIPreferencesStore` (`ui/preferences.py`) atomically storing screen-clamped `(x, y)`, size (`56..140 px`), and opacity (`0.2..1.0`) in `data/ui_preferences.json`, with live drag persistence and right-click layout reset.
- [x] **Unified Desktop Control Center panel**: Built 4-tab `NiraControlCenterWindow` (`ui/control_center.py`) + real backend bridge endpoints (`core/bridge.py`) accessible from Orb context menu & Console `[CTRL]` button:
  - [x] Active Goals, current `PlanStep` progress, Cancel Goal, Autonomy level control, and Proactive Suggestions (`ACCEPT` / `DISMISS`).
  - [x] Memory & Context inspector (session topic/focus, memory search, knowledge topics, runnable learned workflows, Experience Journal, Tavily monthly credit balance).
  - [x] Guardian Health, Safe Mode toggle, Emergency Stop button, Vault & DB Backup, Audit Log viewer, Pending Approvals, and Perception controls routed through `ToolExecutor`.
  - [x] Evolution Version History, journal, manual rollback controls (`VersionRegistry`), and live Orb HUD size/opacity/reset sliders.

---

## Future Enhancements (P2 / Post-v1.0)

- [x] **Wake Word Engine (`"Hey Nira"`)**: Lightweight offline `"Hey Nira"` standby loop (`voice/wake_word.py`: `WakeWordDetector`, `WakeWordSession` with Vosk/Whisper + RMS VAD energy gating) returning to idle after inactivity timeout or `"stop listening"`.
- [x] **Speaker Verification**: Biometric voiceprint gate separate from Whisper STT (`security/authentication/speaker.py`: `SpeakerVerifier`) with `ToolExecutor.voice_auth_check` enforcement, PIN fallback (`AuthSession`), and Control Center UI (`VOICE IDENTITY & PIN FALLBACK`).
- [x] **Multimodal VLM Vision Connector**: Local-first Ollama VLM / optional OpenAI vision connector (`perception/vision.py`: `VisionConnector`) passing base64 screen/camera PNGs alongside WinRT/Tesseract OCR fallback (`perception.read_screen`, `perception.analyze_camera`), hardened by `TrustBoundary` and unified routing (`perception/routing.py`).
- [x] **Isolate Test Persistence Paths**: Added `autouse` fixture in [tests/conftest.py](file:///k:/VS%20codes'/NIRA/tests/conftest.py) routing default `data/` storage targets (`TavilyCreditTracker`, `ExperienceJournal`, `WorkflowStore`, `StateStore`, `MemoryStore`, `SemanticMemoryStore`, `KnowledgeBase`, `BrowserController`, `UIPreferencesStore`, `SecureVault`, `VersionRegistry`, `SandboxWorkspace`, `UpdateManager`, perception save dirs) into `tmp_path`, verified zero `data/` mutations after full `pytest` runs.
- [ ] **Windows Packaging**: Build standalone distributable bundle (e.g. PyInstaller) once Phase 15 and live UAT complete.
