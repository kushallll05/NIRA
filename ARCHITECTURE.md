# NIRA System Architecture

NIRA is structured as a modular, event-driven Windows desktop AI agent. Every user interaction enters through PyQt6 UI, Voice, or the Guardian HTTP API, routes through `NiraCore`, and separates conversational generation (`CognitiveEngine`) from bounded autonomous tool execution (`NiraRuntime` + `ToolExecutor` + `NiraGuardian`).

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    User["User (Text / Voice / Orb / Browser UI)"]

    subgraph UI["Desktop & Web UI Layer (ui/)"]
        Orb["NiraFloatingOrb & UIPreferencesStore (orb_window.py, preferences.py)"]
        Chat["NiraChatWindow (chat_window.py)"]
        Ctrl["NiraControlCenterWindow (control_center.py)"]
        WebUI["GuardianHTTPHandler (server.py)"]
        GUIBridge["GuardianUIBridge (guardian_bridge.py)"]
    end

    subgraph Voice["Voice Layer (voice/)"]
        VC["VoiceController & WakeWordSession (Faster-Whisper / Vosk / Edge TTS)"]
        CSP["ConcurrentSpeechPipeline & AdaptiveTextBuffer"]
    end

    subgraph Core["Orchestration Layer (core/)"]
        Bridge["NiraCoreBridge (bridge.py)"]
        NCore["NiraCore (nira.py)"]
        Bus["EventBus (events/bus.py)"]
        Runtime["NiraRuntime Heartbeat (runtime.py)"]
        State["NiraState + StateStore"]
    end

    subgraph Cognition["Cognition & Memory (cognition/, conversation/, memory/)"]
        Cog["CognitiveEngine (intent, cues, context, streaming)"]
        MM["ModelManager (OllamaModel / OpenAIModel / Vision VLM)"]
        Conv["ConversationManager & Session"]
        Mem["MemoryManager (MemoryStore + SemanticMemoryStore)"]
    end

    subgraph Autonomy["Autonomous Execution (autonomy/)"]
        Loop["NiraInternalLoop (observe -> decide -> plan -> act -> eval)"]
        Goals["GoalManager"]
        Planner["PlanningEngine"]
        Resolver["ActionResolver + ToolSelector"]
        PlanExec["PlanExecutor & ActionRunner"]
        EvalRec["EvaluationEngine & RecoveryEngine"]
        Init["InitiativeEngine & AutonomyController"]
    end

    subgraph SecurityTools["Security Boundary & Tools (security/, tools/)"]
        Exec["ToolExecutor (Policy + Voice Auth Gate)"]
        Auth["AuthorizationEngine + ApprovalManager"]
        Reg["ToolRegistry (59 tools)"]
        Vault["SecureVault, PinAuthenticator & SpeakerVerifier"]
        Perms["PerceptionPermissionGate + VisionConnector (screen / camera)"]
        Tools["BrowserController / Desktop / Files / Web / Learning / Perception"]
    end

    subgraph GuardEvo["Protection & Self-Evolution (guardian/, evolution/)"]
        Guard["NiraGuardian (HealthMonitor, IntegrityChecker, SelfRepairManager, UpdateManager, TrustBoundary, AuditLogger)"]
        Sup["GuardianSupervisor (External OS Process Monitor)"]
        Evo["EvolutionEngine (SandboxWorkspace, SandboxTestRunner, VersionRegistry)"]
    end

    User --> Orb
    User --> Chat
    User --> VC
    User --> WebUI

    Orb --> Chat
    Orb --> Ctrl
    Chat --> Ctrl
    Chat --> Bridge
    Ctrl --> Bridge
    Chat --> CSP
    CSP --> VC
    VC --> Bridge
    WebUI --> GUIBridge
    GUIBridge --> NCore
    Bridge --> NCore

    NCore <--> Bus
    NCore --> Cog
    NCore --> Runtime
    NCore --> State
    NCore --> Guard
    NCore --> Evo

    Cog --> MM
    Cog --> Conv
    Cog --> Mem
    Cog --> Tools

    Runtime --> Loop
    Loop --> Goals
    Loop --> Planner
    Loop --> Resolver
    Loop --> PlanExec
    Loop --> EvalRec
    Loop --> Init

    PlanExec --> Exec
    Exec --> Auth
    Exec --> Reg
    Reg --> Tools
    Tools --> Vault
    Tools --> Perms

    Bus --> Guard
    Sup -. monitors .-> NCore
    Evo --> Guard
```

---

## 2. Directory & Module Breakdown

| Directory | Files | Responsibility |
|-----------|-------|----------------|
| **`core/`** | `nira.py`, `bridge.py`, `paths.py`, `runtime.py`, `events/{bus,event,types}.py`, `identity/identity.py`, `state/{manager,persistence,state}.py` | Central dependency container (`NiraCore`), thread-safe UI facade (`NiraCoreBridge`), frozen/source path & stdio resolver (`core/paths.py`), continuous 100ms tick heartbeat (`NiraRuntime`), pub/sub `EventBus`, persistent SQLite state, identity (`NiraIdentity`). |
| **`cognition/`** | `engine.py`, `context.py`, `intent.py`, `model.py`, `model_manager.py`, `ollama.py`, `openai_model.py`, `tool_selector.py` | Prompt assembly (`Context`), `CognitiveEngine` conversation/typos/aliases/intent classifier, `ModelManager` local-or-cloud routing, deterministic + LLM `ToolSelector`. |
| **`conversation/`** | `manager.py`, `session.py`, `message.py` | Active session history, focus entity & topic tracking across turns. |
| **`memory/`** | `manager.py`, `store.py`, `semantic.py`, `retriever.py`, `formation.py`, `models.py` | SQLite long-term memory (`nira_memory.db`), semantic vector embeddings (`TextEmbedder`, `data/semantic_memory.db`), hybrid ranking, automatic memory extraction. |
| **`autonomy/`** | `controller.py`, `goals.py`, `internal_loop.py`, `observation.py`, `decision.py`, `planning.py`, `action_builder.py`, `action_resolver.py`, `action_runner.py`, `plan_executor.py`, `evaluation.py`, `recovery.py`, `initiative/{engine,opportunity,scheduler,suggester}.py` | Goal queue (`GoalManager`), autonomous cognitive loop, LLM + deterministic plan generation, step resolution/execution, bounded failure retries/replans (`max_retries=2`, `max_replans=2`), and Phase 10 proactive scheduling (`AutonomyLevel`). |
| **`tools/`** | `base.py`, `action.py`, `result.py`, `registry.py`, `executor.py`, `hash_tool.py`, `crypto_security.py`, `browser/browser.py`, `desktop/{controller,desktop_tools}.py`, `files/{controller,file_tools}.py`, `learning/tools.py`, `perception/tools.py`, `vault/tools.py`, `web/tools.py` | 59 registered tools across 7 categories. `ToolExecutor` is the mandatory security chokepoint between cognition/autonomy and every tool. |
| **`security/`** | `authentication/{pin,session,speaker}.py`, `authorization/{authorization,approval}.py`, `vault/{crypto,vault}.py` | PIN auth, MFCC biometric `SpeakerVerifier`, session lockouts, `config/permissions.json` risk-policy enforcement, TTL-bounded approval queue, encrypted `SecureVault` storage (`data/vault/`). |
| **`web/`** | `search_engine.py`, `search_providers.py`, `tavily_tracker.py`, `cache.py`, `page_fetcher.py`, `content_extractor.py`, `browser_fallback.py`, `relevance_ranker.py`, `source_verifier.py`, `citation_manager.py`, `summarizer.py`, `research_engine.py`, `models.py` | Multi-provider search cascade (Tavily w/ 1,000/mo tracker -> Brave -> SerpAPI -> Google News RSS -> Bing -> DuckDuckGo), HTTP retrieval, prompt-injection stripping, relevance scoring, citation-grounded synthesis. |
| **`learning/`** | `web/{searcher,extractor,verifier,knowledge_base,learner}.py`, `demonstration/{models,recorder,extractor,storage,runner}.py`, `experience/{models,journal,reflector}.py` | Verified web fact caching (`KnowledgeBase`), record-extract-replay UI/tool workflows, and post-goal experience reflection (`ExperienceJournal`). |
| **`perception/`** | `permissions.py`, `screen.py`, `camera.py`, `vision.py`, `routing.py` | Phase 12 & 17 Multimodal Perception + VLM Vision Connector: OFF-by-default expiring `PerceptionPermissionGate`, Win32 GDI screen capture + WinRT/Tesseract/Win32 OCR, DirectShow/OpenCV camera frames, local-first Ollama/external `VisionConnector` (`perception.read_screen`, `perception.analyze_camera`), unified perception routing, and `TrustBoundary` sanitization. |
| **`guardian/`** | `watchdog.py`, `supervisor.py`, `updater.py`, `health/monitor.py`, `integrity/checker.py`, `recovery/{coordinator,restart}.py`, `repair/manager.py`, `boundary/trust.py`, `audit/logger.py`, `evolution/{guard,journal}.py` | Independent runtime protection (`NiraGuardian`), external OS process monitor (`GuardianSupervisor`), disk checkpointed updates/rollback (`UpdateManager`), `TrustBoundary`, and secret-redacting `AuditLogger`. |
| **`evolution/`** | `engine.py`, `models.py`, `sandbox/workspace.py`, `testing/runner.py`, `versions/registry.py` | Phase 14 Evolution Engine: isolated sandbox workspace, `pytest` runner, security review (`EvolutionGuard` + static dangerous-call checks), persistent `VersionRegistry`, and automatic health-check rollback. |
| **`voice/`** | `controller.py`, `pipeline.py`, `wake_word.py`, `run_voice.py` | Offline `"Hey Nira"` wake-word standby loop (`WakeWordDetector`, `WakeWordSession`), offline Whisper transcription (`faster-whisper`), Edge TTS + `pyttsx3` fallback, and `AdaptiveTextBuffer` concurrent streaming playback (`sounddevice`, `imageio-ffmpeg`). |
| **`ui/`** | `orb_window.py`, `chat_window.py`, `control_center.py`, `preferences.py`, `guardian_bridge.py`, `server.py`, `static/{index.html,style.css,app.js}` | PyQt6 holographic 3D/depth floating orb (audio-reactive waveform aura, persisted geometry/opacity, screen/cam LEDs), obsidian/lime HUD console, 4-tab Desktop Control Center (including Voice Identity & PIN fallback), and local Guardian HTTP dashboard. |
| **`config/`** | `permissions.json` | Risk-level and per-tool authorization rules (`safe`, `controlled`, `sensitive`, `critical`, `forbidden`). |
| **`distribution/`** | `build_config.py`, `nira.spec`, `installer.iss` | Phase 18 Windows distribution metadata, PyInstaller `--onedir` spec (`dist/NIRA/NIRA.exe`), bundle verifier, portable zip maker, and Inno Setup installer script. |
| **`scripts/`** | `build_windows.py`, `diagnose_emma*.py` | Windows standalone bundle builder/verifier (`--check-only`, `--verify-only`, `--zip`) and TTS audio diagnostics. |
| **Root** | `main.py`, `run_orb.py`, `requirements.txt`, `requirements-packaging.txt`, `.env.example`, `VERSION` | Unified GUI/CLI entrypoint (`main.py` supporting `--safe-mode`, `--supervisor`, `--guardian-ui`, `--voice`, `--hands-free`, `--version`), orb demo (`run_orb.py`), pinned runtime & packaging dependencies, env template. |

---

## 3. Core Execution Flows

### Flow A: Normal Conversation & Safe Web Intelligence
1. User sends text in `NiraChatWindow` -> `ChatWorker` calls `NiraCoreBridge.process_command_stream()` -> `NiraCore.chat_stream()`.
2. `CognitiveEngine.understand_intent()` classifies the prompt as `requires_action=False` (`conversation`).
3. `_build_context()` queries local `MemoryManager` and `KnowledgeBase`.
4. Only if `WebResearchEngine.should_research()` returns `True` (time-sensitive/external queries; **never** self-status/personal queries) does `WebResearchEngine.research()` search Tavily/fallbacks and fetch HTTP text (`browser_fallback=None` so visible Chrome is never opened silently).
5. `ModelManager` streams tokens from local Ollama (`dolphin3.0-llama3:3b`) -> `ChatWorker` updates the UI and feeds `ConcurrentSpeechPipeline` for concurrent TTS playback.

### Flow B: Multi-Step Autonomous Action
1. `understand_intent()` detects an action (`requires_action=True`) and creates a `Goal` (`priority=7`) in `NiraRuntime.goals`.
2. `NiraCore._respond_to_action()` publishes `"Waiting..."` status and blocks the worker thread on `wait_for_goal_execution(goal_id)`.
3. On the next `NiraRuntime` autonomy tick (`NiraInternalLoop`), `PlanningEngine.create_plan()` builds ordered `PlanStep`s (deterministic shortcuts or validated JSON plan from LLM).
4. `PlanExecutor` steps sequentially via `ActionRunner` -> `ActionResolver` / `ToolSelector` -> `ToolExecutor`.
5. `ToolExecutor` validates emergency stop, safe mode, and risk policy, runs the tool, logs to `AuditLogger`, and returns `ToolResult(success=..., verified=...)`.
6. Browser actions marshal onto the single dedicated `NiraBrowserThread` executor so Playwright greenlets remain thread-safe.
7. Upon completion, `autonomy.execution_completed` wakes `_respond_to_action()`, which formats the verified outcome (and page summary/citations when reading URLs).

### Flow C: Approval Pause & Resume
1. When a step resolves to a `sensitive` tool (e.g., `desktop.close_app`, `file.delete_file`, `vault.*`, `perception.grant_access`), `AuthorizationEngine` returns `requires_confirmation=True`.
2. `ToolExecutor` creates a TTL-bounded `ApprovalRequest` (`ApprovalManager`), logs `SECURITY_APPROVAL_REQUESTED`, and returns `authorization_status="require_approval"`.
3. `PlanExecutor` marks the step `waiting_for_approval` and pauses the plan.
4. `NiraChatWindow.refresh_approvals()` polls `get_pending_approvals()` every 1.5s and displays Approve/Reject controls (also exposed via `GuardianUIBridge` / `ui/server.py`).
5. Approving calls `NiraCore.approve_action(request_id)` -> `PlanExecutor.resume(plan)` (or `execute_approved`); rejecting calls `reject_action()`, marking the step failed without executing the tool.

### Flow D: Failure Recovery, Safe Mode & Guardian Watchdog
1. Step failures trigger `EvaluationEngine.evaluate()` -> `RecoveryEngine.recover()` (bounded up to `max_retries=2`, `max_replans=2`).
2. Runtime heartbeats (`RUNTIME_TICK`) feed `NiraGuardian.HealthMonitor` and `IntegrityChecker` (tick progression + `config/permissions.json` baseline hash).
3. Stalled heartbeats (`>10s`), baseline tampering, or manual kill triggers `RecoveryHandler.emergency_stop()`, immediately halting `NiraRuntime`, cancelling all pending approvals, blocking `ToolExecutor`, and revoking `PerceptionPermissionGate` access.
4. When launched via `python -m guardian.supervisor`, `GuardianSupervisor` monitors `NIRA_HEARTBEAT_FILE` (`data/guardian_heartbeat.json`), restarts crashed/frozen child processes, and escalates repeated crashes into `--safe-mode` (`NIRA_SAFE_MODE=1`, forcing `AutonomyLevel.MANUAL`, disabling `InitiativeEngine` & `EvolutionEngine`, and blocking non-`safe` tools).

---

## 4. Key Integration Boundaries

- **Execution Chokepoint**: No UI, planner, or cognitive module may call tool controllers directly during autonomous execution; all tool invocations pass through `ToolExecutor.execute()`.
- **Playwright Thread Affinity**: `BrowserController` owns one single-worker `ThreadPoolExecutor` (`NiraBrowserThread`) wrapped by `@_run_on_browser_thread`.
- **Untrusted External Data**: HTML extracted by `ContentExtractor` and OCR/window text read by `ScreenPerception` are passed through `TrustBoundary` to strip/tag embedded prompt-injection directives before model consumption.
- **Protected Evolution Paths**: `EvolutionGuard.PROTECTED_PATTERNS` prevents automated updates to `security/`, `guardian/`, `core/identity/`, `core/runtime/`, and `config/permissions.json` without `elevated_approval=True`.

