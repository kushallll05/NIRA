# Project State Snapshot

**Snapshot Date**: 2026-11-29  
**Repository Root**: `k:\VS codes'\NIRA`  
**HEAD Commit**: `4ca1eaa` *(with uncommitted Chat Screen `[MIC]` / `[WAKE: OFF]` updates)*  
**Recorded Version**: `1.6.0` (`VERSION` and `NiraIdentity.version` synchronized via `read_app_version()`)

---

## 1. Current Phase & Milestone Status

- **Completed Phases (Code, Offline Unit Tests & Host HTTP/Browser Integration Suites)**: **All 17 roadmap build phases (`Phases 0–16`)** are implemented and verified in automated tests (`Phases 0–16` core + Host-Readiness/Fault Fixes committed in `4ca1eaa`), plus the uncommitted **Chat Screen `[MIC]` & `[WAKE: OFF]`** desktop UI enhancement ready in the working tree:
  - Lazy Faster-Whisper loading via `VoiceController.ensure_whisper_loaded()` ([voice/controller.py](file:///k:/VS%20codes'/NIRA/voice/controller.py)).
  - Shared streaming + biometric voice routing in `NiraCore.process_voice_command_stream()` ([core/nira.py](file:///k:/VS%20codes'/NIRA/core/nira.py)) and `NiraCoreBridge.process_voice_command_stream()` ([core/bridge.py](file:///k:/VS%20codes'/NIRA/core/bridge.py)).
  - Chat Screen `MIC` push-to-talk button (`MicWorker`) and `WAKE: OFF` hands-free `"Hey Nira"` standby toggle (`WakeWordWorker`) in [`ui/chat_window.py`](file:///k:/VS%20codes'/NIRA/ui/chat_window.py), verified in [`tests/test_phase16_voice_identity.py`](file:///k:/VS%20codes'/NIRA/tests/test_phase16_voice_identity.py) (`10 passed`).
- **Immediate Next Steps**:
  - Commit the Chat Screen `[MIC]` & `[WAKE: OFF]` UI updates cleanly.
  - Perform the manual live desktop & microphone hardware walkthrough in [`TASKS.md`](file:///k:/VS%20codes'/NIRA/TASKS.md) (voice loop, Chat Screen `[MIC]` / `[WAKE]` hands-free `"Hey Nira"` / speaker gate, live screen OCR/approvals, Orb + Control Center UX, external `guardian.supervisor`), then proceed to the remaining `P2` capabilities (Multimodal VLM Vision Connector, Windows Packaging).

---

## 2. What Is Currently Working

Verified in code and automated unit tests (runtime live hardware/network/GUI acceptance checks remain pending on host):

- **Core Runtime & Tooling**: `NiraCore`, `NiraRuntime`, `EventBus`, `NiraStateManager`, `StateStore`, and **58 registered tools** (`browser.*` 14, `desktop.*` 9, `file.*` 7, `learning.*` 7, `perception.*` 6, `vault.*` 7, `web.*` 7, `generate_hash` 1).
- **Security & Governance**: `AuthorizationEngine` with [`config/permissions.json`](file:///k:/VS%20codes'/NIRA/config/permissions.json) risk policies, approval pause/resume (`approve_action` / `reject_action`), `SecureVault` with PIN gating, biometric `SpeakerVerifier` + PIN fallback (`AuthSession`), `ToolExecutor.voice_auth_check` gating, `PerceptionPermissionGate`, `TrustBoundary`, `EvolutionGuard`, and `ToolExecutor` Safe Mode enforcement.
- **Cognition & Web Intelligence**: `ModelManager` (`local`, `external`, `auto` modes; `nchapman/dolphin3.0-llama3:3b` + `qwen2.5:3b` + optional `OpenAIModel`), `WebResearchEngine` with Tavily quota tracking (`data/tavily_credits.json`), multi-provider search (`web/search_providers.py`), and `browser_fallback=None` headless protection.
- **Autonomy, Learning & Guardian**: `PlanningEngine`, `RecoveryEngine`, `InitiativeEngine`, `DemonstrationRecorder` / `WorkflowRunner`, `ExperienceJournal`, `NiraGuardian`, `GuardianSupervisor`, `UpdateManager`, and `EvolutionEngine`.
- **UI & Voice Modules**: PyQt6 audio-reactive Floating Orb w/ persisted layout (`ui/orb_window.py`, `ui/preferences.py`), Chat Console w/ `[MIC]` push-to-talk & `[WAKE: OFF]` hands-free toggle (`ui/chat_window.py`), 4-tab Desktop Control Center w/ Voice Identity & PIN fallback (`ui/control_center.py`), Guardian HTTP UI bridge (`ui/server.py`, `ui/guardian_bridge.py`), offline `"Hey Nira"` wake-word loop (`voice/wake_word.py`, `voice/run_voice.py`), and streaming voice pipeline w/ live RMS amplitude (`voice/controller.py`, `voice/pipeline.py`).

---

## 3. Verified Test Suite Status

Latest verified automated runs executed after the final code edits (**533 total passing tests across all 74 test files; zero failures, zero warnings, zero `data/` mutations**):

1. **Offline Unit Test Suite** *(66 test files, excludes 8 host network/socket integration files)*:
   ```powershell
   .venv\Scripts\python.exe -m pytest --ignore=tests\test_browser_click_integration.py --ignore=tests\test_browser_history.py --ignore=tests\test_browser_integration.py --ignore=tests\test_browser_keyboard_integration.py --ignore=tests\test_browser_read_integration.py --ignore=tests\test_browser_tab_list.py --ignore=tests\test_browser_tabs.py --ignore=tests\test_guardian_ui_server.py -ra -W default
   ```
   - **Result**: `519 passed in 28.97s`.

2. **Host Integration Test Suite** *(8 host files run outside sandbox against live localhost sockets & Chrome)*:
   ```powershell
   .venv\Scripts\python.exe -m pytest tests\test_guardian_ui_server.py tests\test_browser_click_integration.py tests\test_browser_history.py tests\test_browser_integration.py tests\test_browser_keyboard_integration.py tests\test_browser_read_integration.py tests\test_browser_tab_list.py tests\test_browser_tabs.py -v
   ```
   - **Result**: `14 passed in 17.95s` (`6` Guardian HTTP server + `8` live Playwright Chrome browser tests).

---

## 4. Known Issues, Limitations & Blockers

1. **Manual Desktop Hardware/UI Walkthrough Still Pending**:
   - All automated offline and host HTTP/Chrome tests pass (`533 passed`), while interactive desktop UAT remains manual on host hardware: microphone/speaker voice roundtrip (`faster-whisper`, `vosk`, `edge-tts`, `sounddevice` / `scripts/diagnose_emma.py`), live Chat Screen `[MIC]` / `[WAKE]` hands-free `"Hey Nira"` & biometric voice enrollment walkthrough, live screen capture OCR/approval indicators, Phase 15/16 Orb & Control Center desktop walkthrough, and `python -m guardian.supervisor` crash-loop escalation.
2. **Sandbox Restrictions**:
   - Inside restricted sandboxes without network/port permissions, `tests/test_guardian_ui_server.py` raises `WinError 10013` and live Chromium Playwright tests hang until run on the host outside the sandbox.
3. **Uncommitted Working Tree State**:
   - The Chat Screen `[MIC]` & `[WAKE: OFF]` updates (`voice/controller.py`, `core/nira.py`, `core/bridge.py`, `ui/chat_window.py`, `tests/test_phase16_voice_identity.py`) and synced docs (`PRD.md`, `TASKS.md`, `CHANGELOG.md`, `STATE.md`) sit cleanly on top of `4ca1eaa` with zero `data/` dirtiness.

---

## 5. Open Product & Engineering Decisions

- **Release Tagging**: Decide whether to tag `v1.6.0` (or `v1.0.0` once manual desktop UAT finishes) after committing these updates.
- **Next Major Milestone (`P2`)**: Choose the next implementation track after manual desktop UAT — **Multimodal VLM Vision Connector** (`img_b64` screen/camera analysis) or **Windows Packaging** (`PyInstaller`).
