# Project State Snapshot

**Snapshot Date**: 2026-11-28  
**Repository Root**: `k:\VS codes'\NIRA`  
**HEAD Commit**: `74f2b2b` *(with uncommitted Phase 15 Frontend, web-research fix, and root documentation updates)*  
**Recorded Version**: `VERSION` = `1.6.0` (`core/identity/identity.py` `NiraIdentity.version` = `"0.1.0"`)

---

## 1. Current Phase & Milestone Status

- **Completed Phases (Code & Automated Unit Tests)**: **All 16 roadmap build phases (`Phases 0–15`)** are now implemented and verified in the offline unit suite, spanning Core/Events/State, Conversation, Memory + Semantic retrieval, Cognition, Tools (58 registered), Autonomy + Initiative (Phase 10), Learning (Phase 11/11B), Multimodal Perception (Phase 12), Guardian + Safe Mode (Phase 13), Evolution Engine (Phase 14), and **Phase 15 Advanced Frontend** (audio-reactive 3D/depth Orb, persisted layout, 4-tab Desktop Control Center).
- **In-Progress / Uncommitted**:
  - Phase 15 Advanced Frontend (`ui/preferences.py`, `ui/control_center.py`, `ui/orb_window.py`, `ui/chat_window.py`, `core/bridge.py`, `voice/pipeline.py`, `voice/controller.py`, `tests/test_phase15_frontend.py`).
  - Suppression of unsolicited browser launches on conversational/status queries (`core/nira.py`, `web/research_engine.py`, `cognition/engine.py`, `tests/test_web_research_engine.py`).
  - Root project documentation suite (`PRD.md`, `ARCHITECTURE.md`, `TASKS.md`, `CONTRIBUTING.md`, `CHANGELOG.md`, `AGENTS.md`, `DECISIONS.md`, `STATE.md`).
- **Immediate Next Steps**:
  - Stage and commit pending working-tree changes (restoring `data/*.json` test mutations first), align `VERSION` / `NiraIdentity.version`, and run live host acceptance validation (`P0` release criteria in [`PRD.md`](file:///k:/VS%20codes'/NIRA/PRD.md)), followed by optional `P2` capabilities (offline wake word, speaker ID, VLM vision connector, Windows packaging).

---

## 2. What Is Currently Working

Verified in code and automated unit tests (runtime live hardware/network/GUI acceptance checks remain pending on host):

- **Core Runtime & Tooling**: `NiraCore`, `NiraRuntime`, `EventBus`, `NiraStateManager`, `StateStore`, and **58 registered tools** (`browser.*` 14, `desktop.*` 9, `file.*` 7, `learning.*` 7, `perception.*` 6, `vault.*` 7, `web.*` 7, `generate_hash` 1).
- **Security & Governance**: `AuthorizationEngine` with [`config/permissions.json`](file:///k:/VS%20codes'/NIRA/config/permissions.json) risk policies, approval pause/resume (`approve_action` / `reject_action`), `SecureVault` with PIN gating, `PerceptionPermissionGate`, `TrustBoundary`, `EvolutionGuard`, and `ToolExecutor` Safe Mode enforcement.
- **Cognition & Web Intelligence**: `ModelManager` (`local`, `external`, `auto` modes; `nchapman/dolphin3.0-llama3:3b` + `qwen2.5:3b` + optional `OpenAIModel`), `WebResearchEngine` with Tavily quota tracking (`data/tavily_credits.json`), multi-provider search (`web/search_providers.py`), and `browser_fallback=None` headless protection.
- **Autonomy, Learning & Guardian**: `PlanningEngine`, `RecoveryEngine`, `InitiativeEngine`, `DemonstrationRecorder` / `WorkflowRunner`, `ExperienceJournal`, `NiraGuardian`, `GuardianSupervisor`, `UpdateManager`, and `EvolutionEngine`.
- **UI & Voice Modules**: PyQt6 audio-reactive Floating Orb w/ persisted layout (`ui/orb_window.py`, `ui/preferences.py`), Chat Console (`ui/chat_window.py`), 4-tab Desktop Control Center (`ui/control_center.py`), Guardian HTTP UI bridge (`ui/server.py`, `ui/guardian_bridge.py`), and streaming voice pipeline w/ live RMS amplitude (`voice/controller.py`, `voice/pipeline.py`).

---

## 3. Verified Test Suite Status

Latest verified automated unit test run (executed across the unit suite with live browser/network integration and sandbox-blocked socket server tests excluded):

```powershell
.venv\Scripts\python.exe -m pytest --ignore=tests\test_browser_click_integration.py --ignore=tests\test_browser_history.py --ignore=tests\test_browser_integration.py --ignore=tests\test_browser_keyboard_integration.py --ignore=tests\test_browser_read_integration.py --ignore=tests\test_browser_tab_list.py --ignore=tests\test_browser_tabs.py --ignore=tests\test_guardian_ui_server.py -q
```

- **Result**: `506 passed in 22.48s` across 64 unit test files (72 test files total in `tests/`), including 8 new tests in `tests/test_phase15_frontend.py`.
- **Targeted Web/Cognition Fix Run**: Earlier targeted run covering the uncommitted web-research/cognition change passed (`96 passed in 2.73s`).

---

## 4. Known Issues, Limitations & Blockers

1. **Unverified Live Host Acceptance Tests**:
   - The 7 Playwright browser integration suites (`test_browser_*`) require live headed Chromium / network access outside the sandbox.
   - `tests/test_guardian_ui_server.py` fails inside restricted sandboxes with `WinError 10013` when attempting to bind a local socket.
   - Live Windows desktop GUI interaction, microphone/speaker voice loop (`faster-whisper`, `edge-tts`, `sounddevice`), screen/camera capture, and live Ollama inference require verification directly on the host desktop.
2. **Version Metadata Mismatch**:
   - Root [`VERSION`](file:///k:/VS%20codes'/NIRA/VERSION) is `1.6.0`, whereas `NiraIdentity.version` in [`core/identity/identity.py`](file:///k:/VS%20codes'/NIRA/core/identity/identity.py) defaults to `"0.1.0"`.
3. **Uncommitted Working Tree State**:
   - Functional web-research guard edits (`core/nira.py`, `web/research_engine.py`, `cognition/engine.py`, `tests/test_web_research_engine.py`) and the 8 root documentation files are currently uncommitted on top of `74f2b2b`.
   - Running `pytest` updates tracked runtime JSON files (`data/experience_journal.json`, `data/tavily_credits.json`, `data/workflows.json`) in the working tree.

---

## 5. Open Product & Engineering Decisions

- **Release Alignment**: Decide whether to sync `NiraIdentity.version` with `VERSION` (`1.6.0`) and create formal git release tags.
- **Commit Strategy**: Decide whether to commit the uncommitted browser-suppression fix separately from the documentation suite (`fix(web): ...` vs `docs: ...`).
- **Scope Alignment**: Decide on timing for host live acceptance runs (`Release Criteria Section 7` in `PRD.md`) and P2 voice/vision items (wake word, speaker ID, VLM vision, Windows packaging).
