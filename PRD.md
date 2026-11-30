# NIRA Product Requirements Document (PRD)

**Product:** NIRA (Neural Interactive Responsive Assistant)  
**Target Release:** 1.0 (Current Version: `1.6.0` in [`VERSION`](file:///k:/VS%20codes'/NIRA/VERSION) and `NiraIdentity`)  
**Document Status:** Active Specification (Synced with Codebase)  
**Last Updated:** 2026-11-27  
**Platform:** Windows Desktop (Python 3.11.9, PyQt6, Playwright, Ollama)  
**Primary Interaction:** Desktop Chat Console, Floating Orb, Voice (STT/TTS)

---

## 1. Product Overview

NIRA is a local-first, security-bounded autonomous desktop AI agent designed for Windows. Rather than acting solely as a stateless chatbot, NIRA unifies conversational reasoning, multi-turn memory, autonomous goal planning, controlled tool execution (browser, desktop, files, encrypted vault, web research, screen/camera perception), continuous background supervision, and sandboxed self-evolution behind a futuristic PyQt6 desktop interface.

---

## 2. Product Vision & Target User

### Primary User
A Windows desktop user who wants a persistent personal computing agent capable of natural conversation, live information lookup, and controlled computer/browser automation through text and voice without surrendering system security or local privacy.

### Vision Pillars
- **Local-First Intelligence**: Default inference via local Ollama (`nchapman/dolphin3.0-llama3:3b` with `qwen2.5:3b` fallback); external APIs (`OpenAIModel`, Tavily/Brave/SerpAPI/Bing) strictly optional.
- **Bounded Autonomy & Verifiability**: Every consequential action goes through `ToolExecutor` -> `AuthorizationEngine` -> `ApprovalManager` -> verified tool execution. Never claim an action succeeded solely because a plan was created.
- **Defense in Depth**: Separate permission gate for screen/camera (`PerceptionPermissionGate`), encrypted credential vault (`SecureVault`), prompt-injection sanitization (`TrustBoundary`), and runtime/external supervision (`NiraGuardian`, `GuardianSupervisor`).
- **Continuous Presence**: Persistent identity, session state (`StateStore`), SQLite + vector semantic memory (`MemoryStore`, `SemanticMemoryStore`), and learned workflows/experiences.

---

## 3. Core Use Cases

| ID | Use Case | Verified Code Path | Expected Outcome |
|----|----------|--------------------|------------------|
| **UC-01** | Ask a general question or chat | `NiraCore.chat` / `chat_stream` -> `CognitiveEngine` | Responds conversationally without creating autonomous goals or launching Chrome. |
| **UC-02** | Open / control a website or tab | `Understand intent` -> `PlanningEngine` -> `ActionResolver` -> `BrowserController` | Navigates Chrome via `NiraBrowserThread`, reuses tabs/history safely, and verifies page state. |
| **UC-03** | Search & synthesize live web facts | `WebResearchEngine` -> `WebSearchEngine` -> `PageFetcher` -> `GroundedSummarizer` | Retrieves Tavily/RSS/Bing/DuckDuckGo sources with citations without opening visible Chrome tabs. |
| **UC-04** | Voice input & spoken replies | `VoiceController` (Faster-Whisper) + `ConcurrentSpeechPipeline` (Edge TTS / `pyttsx3`) | Speech enters the command pipeline; streamed chunks speak without freezing the PyQt6 UI. |
| **UC-05** | Execute a controlled/sensitive action | `ToolExecutor` -> `AuthorizationEngine` -> `ApprovalManager` -> `NiraChatWindow` | Sensitive tools (`desktop.close_app`, `file.delete_file`, `vault.*`, `perception.grant_access`) pause for UI approval and resume only on approval. |
| **UC-06** | Recover from step failure | `EvaluationEngine` -> `RecoveryEngine` -> `NiraInternalLoop` | Bounded retries/replans (`max_retries=2`, `max_replans=2`); failures reported honestly. |
| **UC-07** | Store/retrieve credentials & memories | `MemoryManager` + `SemanticMemoryStore` + `SecureVault` | Passwords, preferences, and target aliases (`insta` <-> `instagram`) persist across sessions. |
| **UC-08** | Grant temporary screen/camera access | `PerceptionPermissionGate` -> `ScreenPerception` / `CameraPerception` | OFF by default; expires automatically; visible badges shown on Orb and Chat Console. |
| **UC-09** | Monitor & recover system health | `NiraGuardian` + `GuardianSupervisor` + `UpdateManager` | Heartbeat/integrity monitoring, emergency stop, `--safe-mode`, and checkpoint rollback. |

---

## 4. Functional Requirements

Priorities: **P0** (Required for v1.0 release), **P1** (Important / core completeness), **P2** (Future enhancement).

### 4.1 Conversation, Intent & Model Management

| ID | Priority | Requirement | Acceptance Criteria | Status |
|----|----------|-------------|---------------------|--------|
| FR-001 | P0 | Accept text commands via desktop chat & bridge | `NiraCoreBridge.process_command` / `process_command_stream` reaches `NiraCore` reliably. | Implemented |
| FR-002 | P0 | Distinguish conversation vs action intents | `CognitiveEngine.understand_intent` creates goals only for action/explicit research requests; self/status questions stay conversational. | Implemented |
| FR-003 | P0 | Normalize prefixes, typos, and target aliases | Leading punctuation, query typos (`nivida`, `passwrd`), and aliases (`insta` <-> `instagram`) resolve cleanly. | Implemented |
| FR-004 | P0 | Avoid claiming success before verified execution | Responses wait on `wait_for_goal_execution` and inspect `ToolResult.verified`. | Implemented |
| FR-005 | P0 | Route LLM calls through `ModelManager` | Supports `local` (Ollama), `external` (OpenAI), and `auto` with configurable fallback. | Implemented |
| FR-006 | P1 | Support compound multi-step commands | Separate requested actions decompose into ordered `PlanStep`s and report per-step outcomes. | Implemented (needs live tuning) |

### 4.2 Planning, Autonomous Execution & Initiative

| ID | Priority | Requirement | Acceptance Criteria | Status |
|----|----------|-------------|---------------------|--------|
| FR-010 | P0 | Validate and plan goals via `PlanningEngine` | Produces 1–12 valid steps; rejects malformed JSON or empty steps. | Implemented |
| FR-011 | P0 | Map steps deterministically & via LLM through `ActionResolver` | Resolves known sites, browser, desktop, file, web, and perception actions to `ToolRegistry`. | Implemented |
| FR-012 | P0 | Track goal/plan lifecycle & recover safely | `GoalManager`, `PlanExecutor`, `EvaluationEngine`, and `RecoveryEngine` enforce bounded retries/replans. | Implemented |
| FR-013 | P1 | Proactive initiative within bounded autonomy | `AutonomyController` (`manual`, `assisted`, `autonomous`, `full_initiative`) + `InitiativeEngine` surface idle suggestions without spawning unwanted browser goals. | Implemented |

### 4.3 Tools (Browser, Desktop, Files, Vault, Web, Perception)

| ID | Priority | Requirement | Acceptance Criteria | Status |
|----|----------|-------------|---------------------|--------|
| FR-020 | P0 | Thread-safe Playwright browser control | All Playwright sync API calls marshal onto `NiraBrowserThread`; repeated opens reuse tabs cleanly. | Implemented |
| FR-021 | P0 | Desktop & file/document tools | Launch/switch/close windows, hotkey/mouse/type, read/write/append/delete files, parse DOCX/XLSX/PDF safely outside `data/vault`. | Implemented |
| FR-022 | P0 | Multi-provider Web Intelligence + Tavily tracking | Cascade across Tavily (monthly `data/tavily_credits.json` budget), Brave, SerpAPI, Google News RSS, Bing, DDG without launching visible Chrome in background. | Implemented |
| FR-023 | P1 | Learning by Demonstration & Experience Reflection | Record/extract/replay workflows (`learning/demonstration/`) and store execution reflections (`learning/experience/`). | Implemented |
| FR-024 | P1 | Explicit, temporary Screen & Camera perception | `PerceptionPermissionGate` keeps screen/camera OFF by default, auto-expires grants, sanitizes OCR text via `TrustBoundary`, and updates UI indicators. | Implemented |
| FR-025 | P2 | Multimodal VLM Vision Connector | `VisionConnector` routes permitted screen/camera PNGs to local Ollama VLMs (`NIRA_VISION_MODEL` / `/api/tags` discovery) or authorized external VLMs (`NIRA_VISION_EXTERNAL`) alongside OCR fallback, hardened by `TrustBoundary` (`perception.read_screen`, `perception.analyze_camera`). | Implemented |

### 4.4 Security, Approvals, Guardian & Evolution

| ID | Priority | Requirement | Acceptance Criteria | Status |
|----|----------|-------------|---------------------|--------|
| FR-030 | P0 | Enforce risk-level policies on all tool calls | `ToolExecutor` checks `emergency_stop`, `safe_mode`, `AuthorizationEngine` (`config/permissions.json`), and `ApprovalManager` (TTL/revocation). | Implemented |
| FR-031 | P0 | Pause for approval and resume safely | Sensitive tools pause plan execution, surface in `NiraChatWindow` & `GuardianUIBridge`, and resume on approval or fail on rejection. | Implemented |
| FR-032 | P0 | Encrypt secrets behind PIN authentication | `SecureVault` uses PBKDF2-SHA256 + AES/Fernet/DPAPI protection; file tools blocked from `data/vault`. | Implemented |
| FR-033 | P1 | Runtime Guardian & External Supervisor | `NiraGuardian` monitors heartbeats & file baselines; `GuardianSupervisor` restarts hung/crashed processes and escalates crash loops to `--safe-mode`; `UpdateManager` supports disk checkpoints/rollback. | Implemented |
| FR-034 | P1 | Sandboxed Evolution Engine | `EvolutionEngine` develops in isolated `SandboxWorkspace`, runs `pytest` in `SandboxTestRunner`, enforces `EvolutionGuard`, and auto-rolls back failed health checks. | Implemented |

### 4.5 Voice & Desktop UI

| ID | Priority | Requirement | Acceptance Criteria | Status |
|----|----------|-------------|---------------------|--------|
| FR-040 | P0 | Non-blocking PyQt6 Orb + Chat Console | `ChatWorker`, `SpeechWorker`, `ApprovalWorker`, and `ConcurrentSpeechPipeline` run off the main Qt thread. | Implemented |
| FR-041 | P0 | Voice STT & streaming TTS | `VoiceController` (Faster-Whisper + Edge TTS + `pyttsx3` fallback) with Chat Screen `[MIC]` push-to-talk + `[WAKE]` hands-free controls speaks responses cleanly. | Implemented |
| FR-042 | P1 | Advanced Frontend Control Center & Audio-Reactive HUD | Full desktop panel for goals, plan steps, memory inspector, Guardian/Evolution controls, persisted orb layout, and live TTS amplitude binding. | Implemented |
| FR-043 | P2 | Dedicated offline wake word & speaker verification | Always-idle local `"Hey Nira"` standby wake-word loop (`WakeWordDetector`, `WakeWordSession`, `"stop listening"` / timeout) and MFCC biometric `SpeakerVerifier` separate from STT, with `ToolExecutor` enforcement, PIN fallback (`AuthSession`), and Control Center panel. | Implemented |
| FR-044 | P2 | Windows standalone packaging | Standalone PyInstaller `--onedir` Windows distribution (`dist/NIRA/NIRA.exe`), portable ZIP builder (`scripts/build_windows.py --zip`), Inno Setup template (`distribution/installer.iss`), frozen path/stdio isolation (`core/paths.py`), and `--version`/`--supervisor`/`--guardian-ui`/`--safe-mode` CLI dispatch. | Implemented |

---

## 5. Non-Functional Requirements

| ID | Area | Requirement |
|----|------|-------------|
| NFR-001 | Responsiveness | Model calls, Playwright automation, web fetching, and TTS/STT must never block the PyQt6 UI thread. |
| NFR-002 | Security | Every tool executes strictly through `ToolExecutor`; external webpage/OCR text is tagged untrusted by `TrustBoundary`. |
| NFR-003 | Reliability | `Safe Mode` blocks all non-`safe` tools and disables proactive initiative; timeouts never report false success. |
| NFR-004 | Privacy | Local Ollama inference and local SQLite storage are default; screen and camera are OFF by default and visibly badged when active. |
| NFR-005 | Maintainability | Clean modular package boundaries; core subsystems accept injected fakes for offline unit testing. |
| NFR-006 | Compatibility | Windows 11 desktop environment, Python 3.11.9, PowerShell-compatible tooling. |

---

## 6. Explicit Non-Goals (v1.0)

- Operating as an unrestricted autonomous agent with arbitrary unguarded shell execution.
- Bypassing CAPTCHAs, Cloudflare checks, OS permissions, or application authentication.
- Permanent silent background screen recording or always-on webcam access.
- Replacing OS-level antivirus or guaranteeing immunity against compromised host binaries.
- Autonomous modification of `security/`, `guardian/`, `core/identity/`, `core/runtime/`, or `config/permissions.json` without explicit elevated authorization.

---

## 7. Release Criteria for v1.0

1. All P0 requirements verified in automated tests and live desktop sessions.
2. Zero regressions across the automated `pytest` unit suite.
3. Live Playwright browser integration suites and Guardian HTTP server tests verified on the Windows host (`14 passed`).
4. Manual live checks passing for voice conversation (`test_emma` diagnostics via `scripts/`), repeated browser navigation, approval pause/resume, screen perception indicator lifecycle, and Guardian Safe Mode.
5. Live desktop verification of the Phase 15 Advanced Frontend Control Center, persisted orb layout, and real-time voice-reactive orb amplitude.
