# Contributing to NIRA

Guidelines for local setup, development workflow, architectural boundaries, and verification before committing changes.

---

## 1. Local Environment Setup

### Prerequisites
- **OS:** Windows 10 / 11
- **Python:** `3.11.9` (configured in `.venv`)
- **Local AI:** [Ollama](https://ollama.com/) running locally with `nchapman/dolphin3.0-llama3:3b` (default) and optional `qwen2.5:3b` fallback.
- **Browser Automation:** Playwright Chromium (`playwright install chromium`).

### Setup Steps (PowerShell)
```powershell
# 1. Create and activate virtual environment
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1

# 2. Install pinned dependencies
pip install -r requirements.txt
playwright install chromium

# 3. Configure environment variables
Copy-Item .env.example .env
# Edit .env to set optional API keys (TAVILY_API_KEY, BRAVE_API_KEY, OPENAI_API_KEY, etc.)
```

---

## 2. Running NIRA & Companion Tools

| Mode | Command | Description |
|------|---------|-------------|
| **Desktop App (Orb + Chat)** | `.venv\Scripts\python.exe main.py` | Starts `NiraCoreBridge`, `NiraGuardian`, `NiraRuntime`, and the PyQt6 floating orb. |
| **Safe Mode Desktop** | `.venv\Scripts\python.exe main.py --safe-mode` | Starts with `AutonomyLevel.MANUAL`, disables `InitiativeEngine` & `EvolutionEngine`, and blocks non-`safe` tools. |
| **Supervised Mode** | `.venv\Scripts\python.exe -m guardian.supervisor` | Runs external OS watchdog (`GuardianSupervisor`) monitoring heartbeats and escalating crash loops to `--safe-mode`. |
| **Guardian Web Dashboard** | `.venv\Scripts\python.exe -m ui.server` | Starts localhost HTTP dashboard (`http://127.0.0.1:8080`) for approvals, audits, integrity, and telemetry. |
| **Voice CLI Loop** | `.venv\Scripts\python.exe -m voice.run_voice` | Starts interactive console voice input/output controller. |
| **Standalone Orb Demo** | `.venv\Scripts\python.exe run_orb.py` | Launches orb UI in visual amplitude demo mode without `NiraCore`. |
| **TTS Audio Diagnostics** | `.venv\Scripts\python.exe scripts\diagnose_emma.py` | Tests Edge TTS streaming (`diagnose_emma_ffmpeg.py` also tests FFmpeg decode + `sounddevice` playback). |
| **Windows Bundle Build** | `.venv\Scripts\python.exe scripts\build_windows.py --zip` | Builds & verifies standalone `dist\NIRA\NIRA.exe` (`--check-only` validates readiness) + portable ZIP (`requirements-packaging.txt`). |

---

## 3. Running Tests

```powershell
# Fast offline unit suite (68 unit test files; excludes live Chrome/network integration & socket server tests)
.venv\Scripts\python.exe -m pytest `
  --ignore=tests\test_browser_click_integration.py `
  --ignore=tests\test_browser_history.py `
  --ignore=tests\test_browser_integration.py `
  --ignore=tests\test_browser_keyboard_integration.py `
  --ignore=tests\test_browser_read_integration.py `
  --ignore=tests\test_browser_tab_list.py `
  --ignore=tests\test_browser_tabs.py `
  --ignore=tests\test_guardian_ui_server.py -q

# Full host test suite (requires networked Chrome & localhost socket permissions)
.venv\Scripts\python.exe -m pytest -q
```

---

## 4. Git Workflow & Commit Conventions

Per `PROJECT_RULES.md`:
- **Branch naming:** Use focused descriptive branches (e.g., `feat/phase-15-control-center`, `fix/browser-tab-reuse`, `chore/docs-sync`).
- **Commit format:** `type(scope): description`
  - Valid types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `polish`.
  - Keep commits atomic (one logical task/fix per commit) and never commit `--allow-empty`.
  - Never commit `.env`, `data/*.db`, `data/vault/`, `logs/`, or test-generated artifacts in `data/*.json`.
- **Windows PowerShell discipline:** Never chain commands with `&&` or `||` in PowerShell scripts or workflow instructions (PowerShell 5.1 rejects `&&`/`||`); run sequential commands individually or use `;`.

---

## 5. Architecture & Coding Rules

1. **Preserve Module Boundaries**:
   - All tools MUST execute through `ToolExecutor.execute()` and register in `ToolRegistry`.
   - All LLM calls MUST route through `ModelManager` (`cognition/model_manager.py`).
   - All Playwright operations MUST execute on `NiraBrowserThread` (`@_run_on_browser_thread` in `tools/browser/browser.py`).
   - All external webpage/OCR text MUST be treated as untrusted data via `TrustBoundary`.
   - Never block the PyQt6 UI thread (`QThread` workers for chat, approvals, and audio).
2. **Preserve Protected Security Paths**:
   - Do not weaken `AuthorizationEngine`, `ApprovalManager`, `SecureVault`, `PerceptionPermissionGate`, `NiraGuardian`, or `EvolutionGuard.PROTECTED_PATTERNS`.
3. **Empirical Verification Required**:
   - Run the affected `pytest` files after your final edit and verify real command output before committing or claiming completion.
   - Do not modify or silence failing tests to force a green run; investigate root causes.

