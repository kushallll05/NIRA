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

---

## Current Sprint / Pending Commits (Immediate)

- [ ] **Commit pending web/cognition chrome-hijack fix**: Stage and commit verified changes in [core/nira.py](file:///k:/VS%20codes'/NIRA/core/nira.py), [web/research_engine.py](file:///k:/VS%20codes'/NIRA/web/research_engine.py), [cognition/engine.py](file:///k:/VS%20codes'/NIRA/cognition/engine.py), and [tests/test_web_research_engine.py](file:///k:/VS%20codes'/NIRA/tests/test_web_research_engine.py).
- [ ] **Commit Phase 15 Advanced Frontend & Documentation updates**: Stage and commit `ui/preferences.py`, `ui/control_center.py`, `ui/orb_window.py`, `ui/chat_window.py`, `core/bridge.py`, `voice/pipeline.py`, `voice/controller.py`, `tests/test_phase15_frontend.py`, and root docs cleanly.
- [ ] **Reconcile root `VERSION` vs `NiraIdentity.version`**: Align `"0.1.0"` in [core/identity/identity.py](file:///k:/VS%20codes'/NIRA/core/identity/identity.py) with `VERSION` (`1.6.0`) or establish a single source of truth read from `VERSION`.

---

## P0 Backlog (Required for v1.0 Live Acceptance)

- [ ] **Execute live Playwright integration suite outside sandbox**: Run `tests/test_browser_*_integration.py`, `test_browser_history.py`, `test_browser_tab_list.py`, and `test_browser_tabs.py` on networked host with Chrome installed.
- [ ] **Execute Guardian HTTP server tests outside sandbox**: Verify all 6 tests in [tests/test_guardian_ui_server.py](file:///k:/VS%20codes'/NIRA/tests/test_guardian_ui_server.py) on host (fails in sandbox solely due to `WinError 10013` socket bind block).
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

- [ ] **Wake Word Engine (`"Hey Nira"`)**: Lightweight offline wake-word activation (`openWakeWord` or keyword spotting) returning to idle after timeout / `"stop listening"`.
- [ ] **Speaker Verification**: Biometric voiceprint gate separate from Whisper STT (`security/authentication/`) for high-confidence voice unlocks alongside PIN fallback.
- [ ] **Multimodal VLM Vision Connector**: Pass base64 screen/camera PNGs directly to multimodal Ollama vision models (e.g. LLaVA / Qwen-VL) when configured alongside WinRT/Tesseract OCR.
- [ ] **Isolate Test Persistence Paths**: Route test-time `ExperienceJournal`, `TavilyTracker`, and `WorkflowStore` writes to `tmp_path` so running `pytest` does not dirty tracked `data/*.json` files.
- [ ] **Windows Packaging**: Build standalone distributable bundle (e.g. PyInstaller) once Phase 15 and live UAT complete.
