# Architecture Decision Records (ADRs)

This document captures key architectural and technical decisions made across NIRA's development (`2026-10-03` to `2026-11-27`), grounded strictly in the implemented modules and verified git history.

---

## ADR-001: Local-First Model Execution with Multi-Mode Fallback

- **Context**: NIRA is a desktop autonomous assistant that handles private conversations, local files, desktop actions, and credentials. Relying solely on remote APIs adds latency, cost, and privacy exposure, while relying solely on a single local model risks failures on complex tasks or offline model unavailability.
- **Decision**: Implement `ModelManager` (`cognition/model_manager.py`) supporting `VALID_MODES = {"local", "external", "auto"}`, defaulting to local Ollama execution (`NIRA_MODEL_MODE=local`, `nchapman/dolphin3.0-llama3:3b` primary with `qwen2.5:3b` fallback) and optional `OpenAIModel` fallback (`NIRA_MODEL_FALLBACK=true` with `OPENAI_API_KEY`).
- **Alternatives Considered**:
  - Cloud-only LLM API integration.
  - Single hard-coded Ollama model with no fallback chain.
- **Consequences**: Preserves offline privacy and zero per-token cost by default, while allowing configuration-driven escalation via `.env` and `model_capabilities.yaml`. Requires Ollama to be running locally for default local inference.

---

## ADR-002: Event-Driven Core Runtime & Persistent State Store

- **Context**: Multiple asynchronous subsystems (UI windows, voice STT/TTS, cognition, autonomy loops, perception permissions, and Guardian health monitoring) must stay synchronized without tight coupling.
- **Decision**: Centralize orchestration in `NiraCore` (`core/nira.py`) using a publish-subscribe `EventBus` (`core/events/bus.py`, `types.py`), a background `NiraRuntime` tick loop (`core/runtime.py`), and `NiraStateManager` / `StateStore` (`core/state/`).
- **Alternatives Considered**:
  - Direct callbacks wired point-to-point between UI widgets and subsystem internals.
- **Consequences**: Cleanly decouples event producers (tools, perception, runtime) from consumers (PyQt6 Orb, Chat Console, Guardian bridge), at the cost of requiring discipline to emit structured events and avoid blocking handlers.

---

## ADR-003: PyQt6 Desktop Orb + Console Paired with Local Guardian Web UI

- **Context**: An interactive desktop assistant requires an always-accessible floating presence (Orb) and command console, whereas Guardian inspection, health diagnostics, and Safe Mode dashboards benefit from an independent local HTTP UI.
- **Decision**: Build native desktop interfaces in PyQt6 (`PyQt6==6.11.0`, `ui/orb_window.py`, `ui/chat_window.py`) paired with an embedded local HTTP dashboard (`ui/server.py`, `ui/guardian_bridge.py`, `ui/static/{index.html,style.css,app.js}`).
- **Alternatives Considered**:
  - Electron or browser-only single frontend for both desktop presence and diagnostics.
- **Consequences**: Enables native Windows desktop integration (`pywin32==312`), low-overhead orb overlays, and direct PyQt signal/slot responsiveness, while keeping Guardian telemetry inspectable over HTTP. Socket binding in restricted sandboxes (`WinError 10013`) requires sandbox exclusions for HTTP server tests.

---

## ADR-004: Single Dedicated Thread Executor for Sync Playwright Automation

- **Context**: Playwright's Python sync API binds internal greenlets to the OS thread that created them; calling browser methods from arbitrary UI, autonomy, or cognition worker threads raises `greenlet.error: Cannot switch to a different thread`.
- **Decision**: Confine all Playwright lifecycle and page operations in `BrowserController` (`tools/browser/browser.py`) onto a single-worker `ThreadPoolExecutor` (`NiraBrowserThread`) via `_run_on_browser_thread`, launched with anti-detection flags and `STEALTH_INIT_SCRIPT`.
- **Alternatives Considered**:
  - Migrating all of `NiraCore` and synchronous tools to `asyncio` event loops.
  - Creating fresh browser instances per command.
- **Consequences**: Eliminates cross-thread `greenlet.error` crashes (`607ca99`) and preserves persistent tab/session state across commands without rewriting synchronous tool execution.

---

## ADR-005: Risk-Tiered Tool Authorization & Human Pause/Resume Gate

- **Context**: An autonomous desktop agent with 58 registered tools spanning browser navigation, desktop input, file deletion, vault secrets, and screen/camera access can cause severe unintended harm if all tools execute unconditionally.
- **Decision**: Route tool calls through `AuthorizationEngine` (`security/authorization/`) backed by [`config/permissions.json`](file:///k:/VS%20codes'/NIRA/config/permissions.json) (`safe: allow`, `controlled: allow`, `sensitive: require_confirmation`, `critical: deny`, `forbidden: deny`) and enforce execution inside `ToolExecutor` (`tools/executor.py`) with `NiraCore.approve_action` / `reject_action` pause-and-resume support plus `emergency_stop`.
- **Alternatives Considered**:
  - Binary allow-all vs block-all execution switch.
  - Per-tool ad-hoc confirmation prompts inside individual tool implementations.
- **Consequences**: Centralizes security policy in data config + one enforcement choke point, prevents policy bypass, and allows interactive human-in-the-loop confirmation without discarding pending task plans.

---

## ADR-006: Hybrid Deterministic + LLM Intent Routing and Bounded Recovery

- **Context**: Pure LLM tool planning is slow and sometimes hallucinates actions on straightforward requests or fails transiently on brittle UI/network states.
- **Decision**: Combine fast deterministic matching and intent classification (`cognition/intent.py`, `cognition/tool_selector.py`, `autonomy/action_resolver.py`) with LLM planning (`autonomy/planning.py`), governed by `RecoveryEngine` (`autonomy/recovery.py`, `max_replans=2`, `max_retries=2`).
- **Alternatives Considered**:
  - Always invoking multi-turn LLM function calling for every utterance.
  - Unbounded retry loops on failed tool calls.
- **Consequences**: Improves responsiveness for obvious local/browser/vault actions while preventing infinite failure loops during autonomous execution.

---

## ADR-007: Headless Multi-Provider Web Intelligence Without Implicit Browser Popups

- **Context**: Searching the web via live headed Chromium for every factual question causes jarring UI interruptions (for example opening Chromium when the user asks *"whats ur current status"* or generic questions behind anti-bot walls) and consumes unnecessary resources.
- **Decision**: Build a headless web search and extraction cascade (`web/search_providers.py`, `PageFetcher`, `ContentExtractor`, `SourceVerifier`, `CitationManager`, `TavilyTracker` tracking quotas in `data/tavily_credits.json`), pass `browser_fallback=None` into `WebResearchEngine` inside `NiraCore`, and gate self/status queries (`SELF_OR_STATUS_PATTERNS`, `EXPLICIT_WEB_PATTERNS`) in [`web/research_engine.py`](file:///k:/VS%20codes'/NIRA/web/research_engine.py) and [`cognition/engine.py`](file:///k:/VS%20codes'/NIRA/cognition/engine.py).
- **Alternatives Considered**:
  - Opening headed Chromium automatically whenever HTTP scraping encounters JS/Cloudflare blocks.
- **Consequences**: Keeps background Q&A silent and non-intrusive; explicit browser actions remain available on demand via `browser.*` tools.

---

## ADR-008: Dual-Layer Guardian Protection & Runtime Safe Mode

- **Context**: Self-healing, crash recovery, and Safe Mode enforcement cannot live exclusively inside the same mutable loop that might hang or misbehave.
- **Decision**: Pair in-process `NiraGuardian` hooks (`guardian/`) with an external `GuardianSupervisor` (`guardian/supervisor.py`), heartbeat monitoring, integrity checking, `TrustBoundary`, and Safe Mode (`NIRA_SAFE_MODE` enforced inside `ToolExecutor`).
- **Alternatives Considered**:
  - Relying only on in-process try/except wrappers or OS manual restarts.
- **Consequences**: Preserves system survivability and enforces Safe Mode tool restrictions even if high-level cognition degrades.

---

## ADR-009: Explicit, Expiring Multimodal Perception Gate

- **Context**: Desktop screenshot capture and camera access pose major privacy risks if enabled silently or left permanently active.
- **Decision**: Implement `PerceptionPermissionGate` (`perception/permissions.py`) defaulting to denied/off, requiring explicit authorization (`perception.grant_access` marked `sensitive`), expiring access automatically, supporting instant revocation (`perception.revoke_access`), and broadcasting `SCREEN_ACCESS_*` / `CAMERA_ACCESS_*` events to live UI indicators.
- **Alternatives Considered**:
  - Static boolean config toggle enabled at startup.
- **Consequences**: Guarantees transparent, time-boxed visual perception with visible user feedback in both the Orb and Chat Console.

---

## ADR-010: Sandboxed Self-Evolution with Automatic Rollback

- **Context**: Enabling NIRA to generate or update its own modules directly in the live workspace risks breaking startup or core security checks.
- **Decision**: Isolate code modifications inside `EvolutionEngine` (`evolution/engine.py`) using `SandboxWorkspace`, `SandboxTestRunner`, `VersionRegistry`, `EvolutionGuard.PROTECTED_PATTERNS`, and `UpdateManager` health checks with automatic rollback on failure (`eba96d8`, `56e47b7`).
- **Alternatives Considered**:
  - Direct in-place patching without isolated workspace testing or health verification.
- **Consequences**: Protects critical core, security, and guardian paths while making automated validation and rollback prerequisites for applying changes.

---

## ADR-011: Local-First Multimodal VLM Vision Connector with TrustBoundary Hardening

- **Context**: Screen OCR (`pytesseract` / WinRT) extracts text strings but misses visual UI layout, icons, diagrams, and camera objects, while forwarding desktop screenshots or webcam frames blindly to cloud APIs creates severe privacy exposure.
- **Decision**: Implement `VisionConnector` (`perception/vision.py`) paired with multimodal `generate_with_images()` support across `OllamaModel`, `OpenAIModel`, and `ModelManager`. Default to local Ollama vision models (`NIRA_VISION_MODEL` or `/api/tags` discovery), block external vision transmission in `"local"` mode unless explicitly enabled (`NIRA_VISION_EXTERNAL` / `"external"` / `"auto"`), preserve OCR fallback when no VLM is configured, and sanitize both prompts and outputs through `TrustBoundary`.
- **Alternatives Considered**:
  - Requiring a cloud OpenAI API key for all visual perception.
  - Passing raw screenshots directly into text-only models.
- **Consequences**: Preserves offline privacy and zero-regression OCR fallback while enabling genuine visual understanding across both `perception.read_screen` and `perception.analyze_camera`.

---

## ADR-012: Frozen-Safe Windows PyInstaller Packaging (`--onedir` + Portable/AppData Isolation)

- **Context**: Shipping NIRA cleanly to Windows desktops requires resolving bundled read-only files (`VERSION`, `config/permissions.json`, `ui/static/`), handling `console=False` GUI stdio where `sys.stdout`/`sys.stderr` may be `None`, keeping `GuardianSupervisor` child relaunches functional without Python installed, and avoiding read-only CWD (`System32` or `Program Files`) write failures—without shadowing third-party `packaging` modules.
- **Decision**: Centralize frozen/source resolution in `core/paths.py` (`resolve_resource`, `resolve_data_path`, `ensure_runtime_stdio`, `init_frozen_environment` supporting `%LOCALAPPDATA%\NIRA` vs portable `NIRA.portable` layout), keep PyInstaller spec/metadata under `distribution/` (`nira.spec`, `build_config.py`, `installer.iss`) with automated verification (`scripts/build_windows.py`), and extend `main.py` (`--version`, `--safe-mode`, `--supervisor`, `--guardian-ui`, `--voice`, `--hands-free`) and `guardian/supervisor.py`.
- **Alternatives Considered**:
  - `--onefile` self-extracting EXE (slow cold boot & temp cleanup overhead per launch) or naming the folder `packaging/` (which shadowed PyPI's `packaging.requirements`).
- **Consequences**: Produces a fast, verified `--onedir` Windows distribution (`dist/NIRA/NIRA.exe`) and portable ZIP while preserving zero-side-effect relative paths for local development and tests.

