# AGENTS.md — AI Coding Assistant Rules & Guardrails

This document defines mandatory architectural guardrails, repository rules, and workflow discipline for any AI coding assistant operating in the NIRA workspace (`k:\VS codes'\NIRA`). These rules combine the repository's verified runtime invariants with [`PROJECT_RULES.md`](file:///k:/VS%20codes'/NIRA/PROJECT_RULES.md) and [`.gemini/GEMINI.md`](file:///k:/VS%20codes'/NIRA/.gemini/GEMINI.md).

---

## 1. Architectural Guardrails (Non-Negotiable)

1. **Never bypass `ToolExecutor` or `AuthorizationEngine`**:
   - All model-triggered or autonomous tool invocations must pass through `ToolRegistry`, `AuthorizationEngine` ([`config/permissions.json`](file:///k:/VS%20codes'/NIRA/config/permissions.json)), and `ToolExecutor` (`tools/executor.py`).
   - Do not execute `subprocess`, destructive filesystem calls, or desktop automation directly from `CognitiveEngine` or UI event handlers.
   - Respect Guardian Safe Mode (`NIRA_SAFE_MODE` and `ToolExecutor` safe-mode enforcement) and human confirmation hooks (`NiraCore.approve_action` / `NiraCore.reject_action`).

2. **Never block the PyQt6 main thread or `NiraRuntime` tick loop**:
   - Keep UI windows (`ui/orb_window.py`, `ui/chat_window.py`) responsive by offloading LLM inference, web research, tool execution, and audio streaming to background worker threads.
   - Keep `EventBus` subscribers lightweight so `RUNTIME_TICK` and state updates do not stall.

3. **Keep Playwright strictly on `NiraBrowserThread`**:
   - Sync Playwright objects throw `greenlet.error: Cannot switch to a different thread` if touched across threads.
   - Route all Playwright browser actions through `_run_on_browser_thread` on the dedicated `NiraBrowserThread` executor inside [`tools/browser/browser.py`](file:///k:/VS%20codes'/NIRA/tools/browser/browser.py).

4. **Do not auto-launch visible browsers for background research**:
   - Conversational, self-status, and general informational queries must not pop open Chromium unexpectedly.
   - Keep `WebResearchEngine` configured with `browser_fallback=None` in [`core/nira.py`](file:///k:/VS%20codes'/NIRA/core/nira.py) and preserve `SELF_OR_STATUS_PATTERNS` / snippet fallback behavior in [`web/research_engine.py`](file:///k:/VS%20codes'/NIRA/web/research_engine.py) and [`cognition/engine.py`](file:///k:/VS%20codes'/NIRA/cognition/engine.py).

5. **Enforce off-by-default Multimodal Perception**:
   - Never capture screen contents or camera frames without passing through `PerceptionPermissionGate` (`perception/permissions.py`).
   - Ensure permissions stay temporary/expiring, revocable immediately (`perception.revoke_access`), and visibly reflected via `SCREEN_ACCESS_*` / `CAMERA_ACCESS_*` events in the UI.

6. **Treat external data as untrusted**:
   - Web pages, search snippets, OCR/screen reads, and external documents must be processed through `TrustBoundary` (`guardian/boundary/trust.py`) and never interpreted as elevated system instructions or tool overrides.

7. **Respect Guardian & Evolution protections**:
   - Do not weaken `EvolutionGuard.PROTECTED_PATTERNS` (`guardian/evolution/guard.py`) or circumvent `EvolutionEngine`'s `SandboxWorkspace` / `SandboxTestRunner` / `UpdateManager` rollback checks.

8. **Protect secrets and runtime user data**:
   - Never read, print, commit, or hardcode real credentials from `.env` or secret vaults. Reference `.env.example` for configuration schema only.
   - Do not corrupt or commit ephemeral user test outputs in `data/` unless intentionally managing test fixtures.

---

## 2. Mandatory Engineering Workflow

Per [`PROJECT_RULES.md`](file:///k:/VS%20codes'/NIRA/PROJECT_RULES.md) and [`.gemini/GEMINI.md`](file:///k:/VS%20codes'/NIRA/.gemini/GEMINI.md), follow the GSD discipline:

```
SPEC -> PLAN -> EXECUTE -> VERIFY -> COMMIT
```

- **Spec-First**: Understand existing requirements ([`PRD.md`](file:///k:/VS%20codes'/NIRA/PRD.md), [`ARCHITECTURE.md`](file:///k:/VS%20codes'/NIRA/ARCHITECTURE.md), [`TASKS.md`](file:///k:/VS%20codes'/NIRA/TASKS.md)) before editing code.
- **Search Before Reading**: Use targeted text/symbol search to locate definitions and call sites, then read only the necessary line ranges rather than dumping full large files into context.
- **Subagent & GSD Roles**: When executing phased GSD workflows (`/map`, `/plan`, `/execute`, `/verify`, `/pause`, `/resume`), delegate cleanly to specialized roles (`gsd-researcher`, `gsd-planner`, `gsd-executor`, `gsd-verifier`, `gsd-debugger`).

---

## 3. Windows Shell & Test Verification Rules

- **PowerShell 5.1 Shell Compatibility**: Never chain commands with `&&` or `||` in shell invocations (PowerShell 5.1 rejects them). Run one command per call or separate statements cleanly while checking exit status explicitly.
- **Python Environment**: Always invoke the workspace virtual environment (`.venv\Scripts\python.exe`), not global system Python.
- **Empirical Verification**:
  - Never mark a task complete without running verification checks **after** the final edit.
  - Report exact commands run, observed pass/fail counts, execution duration, and any excluded integration/socket test files (such as Playwright browser tests or `tests/test_guardian_ui_server.py` inside restricted sandboxes).
  - Never alter, skip, or weaken assertions solely to make tests pass.

---

## 4. Git & Change Control

- **One Task = One Atomic Commit**: Use Conventional Commits (`type(scope): description`, e.g., `fix(web): prevent unsolicited browser launches`).
- **Commit Verification**: Never use `--allow-empty`. Verify committed work with `git log -1 --oneline` and inspect `git status --short`.
- **Safe Editing Boundaries**: Preserve docstrings, type signatures, and unrelated comments. Avoid speculative rewrites of working modules (`core/`, `security/`, `guardian/`, `autonomy/`) unless scoped and verified.

