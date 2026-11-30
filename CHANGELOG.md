# Changelog

All notable changes to the NIRA project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Root [`VERSION`](file:///k:/VS%20codes'/NIRA/VERSION) and `NiraIdentity` share `1.6.0`. Milestones prior to `1.6.0` are grouped chronologically from git commit history (`0048ed5` on `2026-10-03` onward).

---

## [Unreleased]

### Added
- **Phase 18 — Windows Standalone Packaging** *(uncommitted working tree)*:
  - Added [`core/paths.py`](file:///k:/VS%20codes'/NIRA/core/paths.py) (`is_frozen`, `get_bundle_dir`, `get_app_dir`, `get_data_dir`, `resolve_resource`, `resolve_data_path`, `ensure_runtime_stdio`, `init_frozen_environment`) supporting PyInstaller `_MEIPASS`, `%LOCALAPPDATA%\NIRA`, portable `NIRA.portable` side-by-side mode, and `console=False` stdio fallback without affecting source/dev runs.
  - Updated [`core/identity/identity.py`](file:///k:/VS%20codes'/NIRA/core/identity/identity.py), [`security/authorization/authorization.py`](file:///k:/VS%20codes'/NIRA/security/authorization/authorization.py), [`ui/server.py`](file:///k:/VS%20codes'/NIRA/ui/server.py), [`guardian/supervisor.py`](file:///k:/VS%20codes'/NIRA/guardian/supervisor.py) (`default_supervisor_command`), [`core/nira.py`](file:///k:/VS%20codes'/NIRA/core/nira.py), and [`main.py`](file:///k:/VS%20codes'/NIRA/main.py) (`--version`, `--out`, `--safe-mode`, `--supervisor`, `--guardian-ui`, `--voice`, `--hands-free`) for frozen execution.
  - Added [`distribution/`](file:///k:/VS%20codes'/NIRA/distribution/build_config.py) (`build_config.py`, `nira.spec`, `installer.iss`), [`scripts/build_windows.py`](file:///k:/VS%20codes'/NIRA/scripts/build_windows.py), [`requirements-packaging.txt`](file:///k:/VS%20codes'/NIRA/requirements-packaging.txt), and `!distribution/nira.spec` in [`.gitignore`](file:///k:/VS%20codes'/NIRA/.gitignore).
  - Built and verified `dist\NIRA\NIRA.exe` (`642.7 MB` / `753` files) and `dist\NIRA-1.6.0-win64-portable.zip` (`240.2 MB`) via `scripts\build_windows.py --zip`.
  - Added 5 frozen-path and packaging verification tests in [`tests/test_phase18_packaging.py`](file:///k:/VS%20codes'/NIRA/tests/test_phase18_packaging.py).

### Historical (Committed in `8f26a5f`, `92e496b` & `4ca1eaa`)
- **Phase 17 — Multimodal VLM Vision Connector (`8f26a5f`)**:
  - Added [`perception/vision.py`](file:///k:/VS%20codes'/NIRA/perception/vision.py) (`VisionConnector`, `VisionAnalysisResult`) and [`perception/routing.py`](file:///k:/VS%20codes'/NIRA/perception/routing.py) (`match_perception_command`): local-first Ollama VLM discovery (`NIRA_VISION_MODEL` / `/api/tags`), strict privacy separation (`local` mode never leaks frames externally; `NIRA_VISION_EXTERNAL` / `"external"` / `"auto"` opt-in), and `TrustBoundary` input/output sanitization.
  - Added multimodal image generation (`generate_with_images`, `is_vision_model_name`, `OllamaModel.list_models`) across [`cognition/model.py`](file:///k:/VS%20codes'/NIRA/cognition/model.py), [`cognition/ollama.py`](file:///k:/VS%20codes'/NIRA/cognition/ollama.py), [`cognition/openai_model.py`](file:///k:/VS%20codes'/NIRA/cognition/openai_model.py), and [`cognition/model_manager.py`](file:///k:/VS%20codes'/NIRA/cognition/model_manager.py).
  - Upgraded [`perception/screen.py`](file:///k:/VS%20codes'/NIRA/perception/screen.py), [`perception/camera.py`](file:///k:/VS%20codes'/NIRA/perception/camera.py) (`CameraPerception.analyze_frame()`), [`tools/perception/tools.py`](file:///k:/VS%20codes'/NIRA/tools/perception/tools.py) (`perception.analyze_camera`, **59** tools total), [`guardian/boundary/trust.py`](file:///k:/VS%20codes'/NIRA/guardian/boundary/trust.py) (`sanitize_external_text`), [`core/nira.py`](file:///k:/VS%20codes'/NIRA/core/nira.py), [`ui/control_center.py`](file:///k:/VS%20codes'/NIRA/ui/control_center.py), and [`tests/test_phase17_vision_connector.py`](file:///k:/VS%20codes'/NIRA/tests/test_phase17_vision_connector.py).
- **Chat Screen Mic & Wake UI (`92e496b`)**:
  - Updated [`ui/chat_window.py`](file:///k:/VS%20codes'/NIRA/ui/chat_window.py) (`[MIC]` push-to-talk `MicWorker`, `[WAKE: OFF]` `WakeWordWorker`), [`voice/controller.py`](file:///k:/VS%20codes'/NIRA/voice/controller.py) (`ensure_whisper_loaded`), [`core/nira.py`](file:///k:/VS%20codes'/NIRA/core/nira.py), and [`core/bridge.py`](file:///k:/VS%20codes'/NIRA/core/bridge.py) (`process_voice_command_stream`).
- **Phase 16 — Voice Identity, Offline Wake Word & Host-Readiness (`4ca1eaa`)**:
  - Added [`security/authentication/speaker.py`](file:///k:/VS%20codes'/NIRA/security/authentication/speaker.py) (`SpeakerVerifier`), [`voice/wake_word.py`](file:///k:/VS%20codes'/NIRA/voice/wake_word.py) (`WakeWordDetector`, `WakeWordSession`), `ToolExecutor.voice_auth_check`, Control Center Voice Identity panel, `NiraIdentity` single-source `VERSION` sync (`read_app_version()`), [`tests/conftest.py`](file:///k:/VS%20codes'/NIRA/tests/conftest.py) data isolation, and [`tests/test_phase16_voice_identity.py`](file:///k:/VS%20codes'/NIRA/tests/test_phase16_voice_identity.py).

---

## [1.6.0] - 2026-11-28

Covers repository commits `0c27ded` through `4bf6af4` (`2026-11-23` to `2026-11-28`).

### Added
- **Phase 15 — Advanced Frontend (`4bf6af4`)**:
  - Added [`ui/preferences.py`](file:///k:/VS%20codes'/NIRA/ui/preferences.py) (`OrbPreferences`, `UIPreferencesStore`) for atomic persistence and screen clamping of orb coordinates, size (`56..140 px`), and opacity (`0.2..1.0`).
  - Added [`ui/control_center.py`](file:///k:/VS%20codes'/NIRA/ui/control_center.py) (`NiraControlCenterWindow`, `ControlActionWorker`) providing a 4-tab PyQt6 desktop Control Center (`GOALS & PLANS`, `MEMORY & INTEL`, `GUARDIAN & SAFETY`, `EVOLUTION & HUD`) backed by non-blocking workers and live telemetry refresh.
  - Upgraded [`ui/orb_window.py`](file:///k:/VS%20codes'/NIRA/ui/orb_window.py) with layered 3D depth shading, counter-rotating orbital HUD rings & particles, acoustic waveform halo, Safe Mode hazard ring, persisted geometry/opacity, and `"Open Control Center"` / `"Reset Orb Layout"` context menu actions.
  - Extended [`core/bridge.py`](file:///k:/VS%20codes'/NIRA/core/bridge.py) with `get_control_center_snapshot()` and safe control actions (goal cancellation, autonomy level, suggestion accept/dismiss, memory search, workflow run, Safe Mode toggle, Emergency Stop, `ToolExecutor`-routed perception grant/revoke, DB backup, Evolution rollback).
  - Updated [`voice/pipeline.py`](file:///k:/VS%20codes'/NIRA/voice/pipeline.py) (`calculate_normalized_rms`, chunked `sd.OutputStream` amplitude emission, `ConcurrentSpeechPipeline.amplitude_changed`), [`voice/controller.py`](file:///k:/VS%20codes'/NIRA/voice/controller.py) (`on_amplitude` callback), and [`ui/chat_window.py`](file:///k:/VS%20codes'/NIRA/ui/chat_window.py) (`voice_amplitude_changed` signal, `[CTRL]` Control Center button, `EXECUTING` step status label).
  - Added unit/UI integration tests in [`tests/test_phase15_frontend.py`](file:///k:/VS%20codes'/NIRA/tests/test_phase15_frontend.py).
- **Documentation Suite Refresh (`bdea332`)**:
  - Updated [`PRD.md`](file:///k:/VS%20codes'/NIRA/PRD.md) and added [`ARCHITECTURE.md`](file:///k:/VS%20codes'/NIRA/ARCHITECTURE.md), [`TASKS.md`](file:///k:/VS%20codes'/NIRA/TASKS.md), [`CONTRIBUTING.md`](file:///k:/VS%20codes'/NIRA/CONTRIBUTING.md), `CHANGELOG.md`, [`AGENTS.md`](file:///k:/VS%20codes'/NIRA/AGENTS.md), [`DECISIONS.md`](file:///k:/VS%20codes'/NIRA/DECISIONS.md), and [`STATE.md`](file:///k:/VS%20codes'/NIRA/STATE.md).
- **Phase 12 — Multimodal Perception (`74f2b2b`)**:
  - Added `PerceptionPermissionGate`, `ScreenPerception`, and `CameraPerception` under `perception/`.
  - Registered 6 `perception.*` tools (`capture_camera`, `capture_screen`, `grant_access`, `read_screen`, `revoke_access`, `status`) in `tools/perception/`.
  - Added screen/camera event types (`SCREEN_ACCESS_GRANTED`, `SCREEN_ACCESS_REVOKED`, `CAMERA_ACCESS_GRANTED`, `CAMERA_ACCESS_REVOKED`) in [`core/events/types.py`](file:///k:/VS%20codes'/NIRA/core/events/types.py) and live active-access indicators in the Orb and Chat UI.
- **Phase 14 — Self-Evolution Engine (`eba96d8`)**:
  - Added `EvolutionEngine`, `SandboxWorkspace`, `SandboxTestRunner`, and `VersionRegistry` under `evolution/` with automated health-check rollback support.
- **Phase 13 — Guardian Supervisor & Safe Mode (`d0444ef`, `56e47b7`)**:
  - Added external `GuardianSupervisor`, `UpdateManager`, `NIRA_SAFE_MODE` runtime enforcement inside `ToolExecutor`, heartbeat synchronization, and `GuardianUIBridge` telemetry updates.
- **Phase 11B — Demonstration Learning & Experience Memory (`7525891`)**:
  - Added `DemonstrationRecorder`, `WorkflowExtractor`, `WorkflowStore`, and `WorkflowRunner` under `learning/demonstration/`.
  - Added `ExperienceJournal` and `ExperienceReflector` under `learning/experience/`.
- **Phase 10 — Autonomous Initiative Engine (`0c27ded`)**:
  - Added `AutonomyController` alongside `InitiativeEngine`, `OpportunityDetector`, `PriorityScheduler`, and `ProactiveSuggester` under `autonomy/initiative/`.

### Changed
- **Complete Codebase Audit & Cleanup (`69400ed`, `6ba6104`, `cc884df`)**:
  - Removed 226 lines of unused, duplicated, or dead code across source modules while preserving all existing behavior and APIs.
  - Cleaned obsolete artifacts and audited dependencies in [`requirements.txt`](file:///k:/VS%20codes'/NIRA/requirements.txt).
  - Polished the Orb window and Chat Console UI (`ui/orb_window.py`, `ui/chat_window.py`) without altering underlying behavior.

### Fixed
- **Prevented Unsolicited Browser Launches on Conversational & Status Queries (`bdea332`)**:
  - Updated [`core/nira.py`](file:///k:/VS%20codes'/NIRA/core/nira.py) to initialize `WebResearchEngine(..., browser_fallback=None)` so background research does not open a visible Chromium browser window.
  - Added `SELF_OR_STATUS_PATTERNS` and `EXPLICIT_WEB_PATTERNS` in [`web/research_engine.py`](file:///k:/VS%20codes'/NIRA/web/research_engine.py) with snippet fallback instead of invoking `browser_fallback`.
  - Updated `_is_informational_query`, `_fetch_live_fallback_response`, and `understand_intent` in [`cognition/engine.py`](file:///k:/VS%20codes'/NIRA/cognition/engine.py) to keep self-identity and status queries local.
  - Added regression coverage in [`tests/test_web_research_engine.py`](file:///k:/VS%20codes'/NIRA/tests/test_web_research_engine.py).
- **Browser Concurrency, Target Aliases & Idle Browsing (`607ca99`)**:
  - Fixed idle assistance triggering random background web browsing.
  - Resolved Playwright cross-thread `greenlet.error` by marshaling browser work onto a dedicated `NiraBrowserThread` executor via `_run_on_browser_thread` in [`tools/browser/browser.py`](file:///k:/VS%20codes'/NIRA/tools/browser/browser.py).
  - Added target aliases (`insta` <-> `instagram`) and direct Tavily balance answers.
- **Safety Guards & Platform Case Sensitivity (`69400ed`, `6ba6104`)**:
  - Added string type guards in [`web/browser_fallback.py`](file:///k:/VS%20codes'/NIRA/web/browser_fallback.py).
  - Fixed Windows Notepad executable path case-sensitivity failure in `tests/test_desktop_tools.py`.

### Security
- Enforced expiring, off-by-default permissions for screen and camera capture (`PerceptionPermissionGate`) requiring explicit grant/confirmation (`perception.grant_access`).
- Enforced `Safe Mode` restrictions at execution time in `ToolExecutor` and isolated experimental code mutations inside `SandboxWorkspace`.

---

## [Pre-1.6.0 Milestones] - 2026-10-04 to 2026-11-23

Covers commits `4502a79` through `163fca6` leading up to the Phase 10–14 expansion.

### Added
- **Semantic Memory & Multi-Source Web Intelligence (`c1b2737`, `3fa11cd`, `163fca6`)**:
  - Added vector/semantic memory (`memory/semantic.py`) alongside `MemoryManager` retrieval and formation.
  - Added `WebSearchEngine`, `PageFetcher`, `ContentExtractor`, `SourceVerifier`, `CitationManager`, `RelevanceRanker`, `GroundedSummarizer`, `WebResearchEngine`, Google News RSS and Bing provider fallbacks, and Tavily monthly credit tracking (`web/tavily_tracker.py`, `data/tavily_credits.json`).
- **Desktop, Document & Security Vault Tools (`e298d1d`, `8e221c5`, `cdd9051`, `49ef67a`)**:
  - Added desktop application control tools (`desktop.*`), file & document tools (`file.*` supporting TXT, DOCX, XLSX, PDF via optional dependencies), and `SecureVault` (`vault.*`) protected by PIN authentication and encrypted storage.
- **Voice Input & Streaming Speech Output (`3b4455f`, `5b3b1f8`, `b62e3b7`)**:
  - Integrated Faster-Whisper speech-to-text (`faster-whisper`) and Edge TTS (`edge-tts` Emma voice) with FFmpeg decoding (`imageio-ffmpeg`), `pyttsx3` fallback, and concurrent streaming speech playback in `voice/`.
  - Added audio diagnostics scripts (`scripts/diagnose_emma.py`, `scripts/diagnose_emma_ffmpeg.py`).
- **Local LLM, HUD UI & Browser Automation (`ea37886` .. `f60a5eb`)**:
  - Integrated local Ollama inference (`nchapman/dolphin3.0-llama3:3b` primary, `qwen2.5:3b` fallback) and optional `OpenAIModel` in `ModelManager`.
  - Built the PyQt6 Orb and Obsidian HUD/Console UI (`ui/orb_window.py`, `ui/chat_window.py`), Guardian web dashboard (`ui/server.py`, `ui/static/`), and Playwright `BrowserController` (`browser.*`, `STEALTH_INIT_SCRIPT`).
  - Added intent-to-goal bridging and cryptographic hashing toolkit (`tools/crypto_security.py`, `tools/hash_tool.py`).
- **Cognition, Autonomy & Tool Execution Foundations (`4502a79` .. `d04b7e5`, `dd1f397`)**:
  - Built `NiraCore`, `NiraRuntime`, `EventBus`, `NiraStateManager`, `StateStore`, `ConversationManager`, `CognitiveEngine`, `PlanningEngine`, `ActionResolver`, `PlanExecutor`, `RecoveryEngine`, `ToolRegistry`, and `ToolExecutor`.

### Security
- Added `AuthorizationEngine` (`dd1f397`) enforcing risk-level policies from [`config/permissions.json`](file:///k:/VS%20codes'/NIRA/config/permissions.json) with human approval/rejection pause-and-resume (`approve_action` / `reject_action`).
- Added `SecureVault` cryptographic secret storage, PIN authentication, and session gating (`security/`).

---

## [0.1.0] - 2026-10-03

### Added
- **Initial NIRA Foundation (`0048ed5`)**:
  - Created repository structure, initial agent runtime scaffolding, and `NiraIdentity` (`name="Nira"`, `version="0.1.0"`, `role="Autonomous Desktop AI Agent"`).
