# NIRA System-Wide QA Audit & Verification Report

**Audit Date:** 2026-11-30  
**Repository State:** `c303308` (`feat(packaging): implement Phase 18 Windows PyInstaller bundle, frozen paths, and installer`) + QA fixes & regression tests  
**Python Environment:** `Python 3.11.9` (`K:\VS codes'\NIRA\.venv\Scripts\python.exe`)  

---

## 1. Overall Project Health

**Status: HEALTHY (PASS after QA fixes)**

All **549** automated tests pass (`0` failures, `0` skipped) in `57.14s` after fixes, with **77%** statement coverage (`14,630` statements, `3,336` missed) across all NIRA packages (`autonomy`, `cognition`, `core`, `evolution`, `guardian`, `learning`, `memory`, `perception`, `security`, `tools`, `ui`, `voice`, `web`).  
Live end-to-end execution tests verified real Ollama inference + dead-port failover, Edge TTS ("Emma") PCM synthesis + pyttsx3 offline fallback, PyQt6 Orb/Chat/Control Center + packaged `dist\NIRA\NIRA.exe --version`, Playwright Chromium automation + crash recovery, DPAPI/PBKDF2 `SecureVault` + lockout + emergency stop, Guardian HTTP dashboard (`/api/dashboard`), and `GuardianSupervisor` crash-to-`--safe-mode` escalation.

---

## 2. Feature-Wise Status Summary

| Feature | Test Type | Status | Issues |
|---|---|---|---|
| AI Engine (`cognition/`) | Live E2E + Unit | PASS | None after audit. Live `nchapman/dolphin3.0-llama3:3b` chat + streaming + dead-port failover to `qwen2.5:3b` verified. |
| Voice (`voice/`) | Live E2E + Unit | PASS | Emoji/punctuation cleaning, chunking, 15 mic candidates detected, live Edge TTS (`44,928` PCM samples), and pyttsx3 (`Microsoft Zira Desktop`) verified. Physical mic speech capture not tested unattended. |
| GUI & Packaging (`ui/`, `NIRA.exe`) | Live E2E + Unit | PASS | `NiraFloatingOrb` (`96px`), `NiraChatWindow` (`MIC`, `WAKE: OFF`), `NiraControlCenterWindow` (`4` tabs), and `dist\NIRA\NIRA.exe --version` (`NIRA 1.6.0`) verified. |
| Runtime & Autonomy (`core/`, `autonomy/`) | Live E2E + Unit | PASS | `NiraRuntime` tick loop, `NiraInternalLoop` cycle execution, `GoalManager`, `PlanningEngine`, `PlanExecutor`, `EvaluationEngine`, and `RecoveryEngine` verified. |
| Tool System (`tools/`) | Live E2E + Unit | PASS | `59` tools registered; `ToolExecutor` validation, unknown-tool blocking, and `.env` / protected-directory blocking fixed (`tools/files/controller.py`). |
| Browser Automation (`tools/browser/`) | Live E2E + Unit | PASS | Initial E2E failed on `browser.close_tab` with default `-1`; fixed in `tools/browser/browser.py` and re-verified against live local HTTP server + crash recovery. |
| Authorization & Guardian (`security/authorization/`, `guardian/`) | Live E2E + Unit | PASS | Critical tier blocked, user rejection prevented `file.delete_file`, `emergency_stop()` blocked execution, voice-auth denial blocked `file.delete_file`, `GuardianHTTPHandler` & `GuardianSupervisor` `--safe-mode` escalation verified. |
| Secure Vault (`security/vault/`) | Live E2E + Unit | PASS | PBKDF2 + Windows DPAPI roundtrip, 5-attempt lockout, corrupted `vault.enc` rejection while staying locked, and `file.read_text` vault-path denial verified. |
| Memory & State (`memory/`, `core/state/`) | Live E2E + Unit | PASS | Initial corrupted SQLite test crashed `MemoryStore.__init__`; fixed with corrupted DB quarantine & recovery (`memory/store.py`). State persistence & corrupted JSON recovery verified. |
| Perception (`perception/`) | Live E2E + Unit | PASS | Off-by-default (`screen`/`camera` denied), temporary timed grant, and immediate `revoke_all()` verified. No local VLM pulled (`ocr_fallback` path active). |

---

## 3. Features Discovered

- **Core & Runtime (`core/`)**: `NiraCore`, `NiraRuntime`, `EventBus`, `NiraState`, `NiraStateManager`, `StateStore`, `NiraIdentity`, `core/paths.py`, `core/bridge.py`.
- **AI Engine (`cognition/`)**: `CognitiveEngine`, `OllamaModel`, `OpenAIModel`, `ModelManager` (primary/fallback/vision), `ToolSelector`, `ContextBuilder`, `IntentClassifier`.
- **Voice System (`voice/`)**: `VoiceController`, `WakeWordEngine`, `ConcurrentSpeechPipeline`, `AdaptiveTextBuffer`, `clean_text_for_speech`, Edge TTS ("Emma") + `pyttsx3` fallback, audio interruption.
- **GUI & Packaging (`ui/`, `dist/NIRA/`)**: PyQt6 `NiraFloatingOrb`, `NiraChatWindow`, `NiraControlCenterWindow`, `GuardianBridge`, `GuardianHTTPHandler` (`/api/dashboard`), PyInstaller `NIRA.exe` (`1.6.0`).
- **Autonomy & Learning (`autonomy/`, `learning/`)**: `GoalManager`, `PlanningEngine`, `ActionResolver`, `ActionRunner`, `PlanExecutor`, `EvaluationEngine`, `RecoveryEngine`, `NiraInternalLoop`, `InitiativeEngine`, `ExperienceJournal`, `DemonstrationRecorder/Runner`, `WebLearner`.
- **Tooling & Browser (`tools/`)**: `ToolRegistry` (`59` tools), `ToolExecutor`, `FileController` + document readers (`docx`, `xlsx`, `csv`), `DesktopController`, `BrowserController` (`NiraBrowserThread` Playwright Chromium), `CryptoSecurityTools`, `PerceptionTools`, `VaultTools`, `WebTools`.
- **Security, Vault & Guardian (`security/`, `guardian/`, `evolution/`)**: `AuthorizationEngine` (`safe`, `controlled`, `sensitive`, `critical`, `forbidden`), `ApprovalManager`, `PinAuthenticator`, `AuthSession`, `SpeakerVerifier`, `SecureVault` + `VaultCrypto` (PBKDF2 + DPAPI), `AuditLogger`, `TrustBoundary`, `IntegrityChecker`, `GuardianWatchdog`, `GuardianSupervisor` (`--safe-mode` escalation), `EvolutionEngine` + `EvolutionGuard`.
- **Memory & Web (`memory/`, `web/`)**: `MemoryStore` (SQLite), `SemanticMemory`, `MemoryFormation`, `MemoryRetriever`, `WebResearchEngine`, multi-provider search (`DuckDuckGo`, `Bing`, `Google News RSS`, `Brave`, `Tavily`, `SerpAPI`), `WebCache`, `ContentExtractor`, `SourceVerifier`.

---

## 4. Real Execution vs. Mocked vs. Untested Features

### Successfully Tested in Real Execution (No Mocks)
- **Ollama Connectivity & Failover (`A_ai_engine`)**: Real `127.0.0.1:11434` (`nchapman/dolphin3.0-llama3:3b` and `qwen2.5:3b`), `core.chat()`, `core.chat_stream()`, and dead-port `127.0.0.1:59999` fallback to `qwen2.5:3b`.
- **Voice Processing & TTS (`B_voice`)**: `clean_text_for_speech` emoji/punctuation sanitization, `AdaptiveTextBuffer` chunking, Windows mic enumeration (`15` device candidates), live Edge TTS PCM synthesis (`44,928` samples), and `pyttsx3` (`Microsoft Zira Desktop`) initialization.
- **PyQt6 GUI & Packaged EXE (`C_gui_and_exe`)**: Real widget instantiation (`NiraFloatingOrb`, `NiraChatWindow`, `NiraControlCenterWindow`) and `dist\NIRA\NIRA.exe --version --out` (`NIRA 1.6.0`).
- **Runtime, Memory & State Persistence (`D_I_runtime_and_persistence`)**: `NiraCore.start()` -> `4` runtime ticks -> SQLite save -> clean stop -> reload restoring focus and memory count.
- **Playwright Browser E2E (`F_browser_e2e`)**: Real headless Chromium against a live local `ThreadingHTTPServer`: `browser.open`, `browser.read_page`, `browser.type`, `browser.click` (DOM mutation `CLICKED:NIRA` verified), `browser.press_key`, `browser.scroll`, `browser.navigate`, `browser.back`, `browser.forward`, `browser.new_tab`, `browser.list_tabs` (`2` tabs), `browser.switch_tab`, `browser.close_tab` (after fix), invalid URL rejection, and simulated browser crash + recovery.
- **Security, Vault & Guardian (`E_G_H_security_and_vault`, `J_guardian_http_and_supervisor`)**: `59`-tool registry, critical/unknown blocking, rejected `file.delete_file` preserving disk state, `SecureVault` PBKDF2+DPAPI roundtrip + 5-PIN lockout + corrupted `vault.enc` rejection, `.env` / `C:\Windows` / `data/vault` file read blocking, `emergency_stop()`, live HTTP `GET /api/dashboard` (`200 OK`), and real subprocess crash -> `GuardianSupervisor` restart -> `--safe-mode` escalation.

### Tested With Mocks (Unit / Regression Tests)
- Cloud search APIs (`Brave`, `Tavily`, `SerpAPI`) and `OpenAIModel` HTTP responses in `pytest` unit suites.
- `tests/test_qa_regressions.py::test_browser_close_tab_default_index_closes_active_tab` mocks Playwright `Page`/`BrowserContext` objects for deterministic CI execution (complementing the real Chromium E2E run).
- `tests/test_guardian_phase13.py` / `tests/test_evolution_engine.py` mock subprocess/update hooks in isolated unit tests (complementing the real `GuardianSupervisor` child-process E2E test).

### Not Tested & Why
- **Live physical microphone audio capture & speaker-embedding voice enrollment**: Cannot speak physically into hardware microphone in automated CI; mitigated by enumerating real audio input devices (`15` candidates) and running `SpeakerVerifier` + `WakeWordEngine` unit tests (`90%` and `81%` coverage).
- **External `OpenAIModel` live API call**: `OPENAI_API_KEY` cloud spend / external dependency avoided during automated audit; covered via `tests/` (`70%` coverage).
- **Local VLM (`NIRA_VISION_MODEL`) live inference**: `ollama list` showed only text models (`nchapman/dolphin3.0-llama3:3b`, `qwen2.5:3b`) installed; `ocr_fallback` routing and vision connector unit tests passed.

---

## 5. Bugs Discovered, Root Causes & Fixes Implemented

### Bug 1: `browser.close_tab` failed when called without explicit `index`
- **Root Cause**: `BrowserCloseTabTool.execute` in `tools/browser/browser.py` defaulted missing `index` to `-1` (`arguments.get("index", -1)`) and lacked `optional_arguments = {"index"}`, whereas `BrowserController.close_tab(index)` unconditionally rejected `index < 0` with `"Invalid tab index: -1"`.
- **Fix (`tools/browser/browser.py`)**: Added `optional_arguments = {"index"}` to `BrowserCloseTabTool` and updated `BrowserController.close_tab(self, index: int = -1)` so `index == -1` resolves to the active tab (or last tab), while `index < -1` or `index >= len(pages)` still fails cleanly.
- **Verification**: Real Playwright Chromium E2E `F_browser_e2e` passed (`failed_steps: {}`), plus regression test `test_browser_close_tab_default_index_closes_active_tab`.

### Bug 2: `file.read_text` could read `.env` secret files and Windows `PROTECTED_DIRECTORIES`
- **Root Cause**: `FileController.read_text` in `tools/files/controller.py` enforced `_is_vault_protected()` (`data/vault`) but never called `_is_protected()` (`C:\Windows`, `C:\Program Files`, `C:\Program Files (x86)`) or checked for `.env` credential files, allowing `file.read_text(".env")` and `file.read_text(r"C:\Windows\System32\drivers\etc\hosts")` to succeed.
- **Fix (`tools/files/controller.py`)**: Added `_is_secret_file()` (blocks `.env` and `.env.*` while preserving `.env.example`/`.env.template`/`.env.sample`) and enforced both `_is_secret_file()` and `_is_protected()` in `FileController.read_text()`.
- **Verification**: Live boundary E2E `file_boundaries` passed (`vault_read_blocked=True`, `env_read_blocked=True`, `outside_read_blocked=True`), plus regression test `test_file_controller_blocks_secret_env_and_protected_dirs`.

### Bug 3: Corrupted `nira_memory.db` crashed `MemoryStore` / `NiraCore` startup on Windows
- **Root Cause**: `MemoryStore._initialize_database()` in `memory/store.py` did not handle `sqlite3.DatabaseError` when opening an existing corrupted database, and `with self._connect() as connection:` did not close the SQLite handle before file replacement on Windows (`WinError 32`).
- **Fix (`memory/store.py`)**: Extracted `_create_schema()` with explicit `try ... finally: connection.close()`, caught `sqlite3.DatabaseError` in `_initialize_database()`, and added `_quarantine_corrupted_database()` to rename corrupted DB files to `<name>.corrupt.<timestamp>` before recreating a clean schema.
- **Verification**: Live edge E2E `corrupt_memory_db` passed, plus regression test `test_memory_store_recovers_from_corrupted_sqlite_db`.

### Files Modified / Added
- Modified: `tools/browser/browser.py`, `tools/files/controller.py`, `memory/store.py`
- Added: `tests/test_qa_regressions.py`, `NIRA_QA_REPORT.md`

---

## 6. Security & Performance Findings

- **Security Findings**:
  - Authorization tiers (`safe`, `controlled`, `sensitive`, `critical`, `forbidden`), user approval/rejection persistence, `SecureVault` PBKDF2 + DPAPI + lockout, `voice_auth_check`, `PerceptionPermissionGate` off-by-default grants, `TrustBoundary`, and `emergency_stop()` all enforced as designed.
  - `.env` and `PROTECTED_DIRECTORIES` read gap in `FileController.read_text` was discovered and closed.
  - Static AST audit across all **244** `.py` files found `0` bare `except:` clauses, `0` assertion-less tests, and `0` skipped tests.
- **Performance Findings**:
  - Full `pytest` suite (`549` tests) completed in `57.14s` (under coverage).
  - Live Ollama generation measured `5.16s–5.72s` per fallback completion with `1.5s` connect-timeout detection on dead endpoint `127.0.0.1:59999`.
  - Live Playwright E2E (browser launch, 15 actions, crash & recovery) completed in `2.71s`.
  - `NiraCore` startup/tick/stop cycle completed in `0.40s`.

---

## 7. Test Results & Coverage

- **Before Fixes**:
  - `.venv\Scripts\python.exe -m pytest -v`: **`546 passed in 59.10s`** (`76` files).
  - Live E2E (`e2e_audit.py`): `6/7` PASS, **`F_browser_e2e` FAIL** (`close_tab: Invalid tab index: -1`).
  - Live Edge Audit (`e2e_edge_audit.py`): `corrupt_memory_db` FAIL (`DatabaseError`), `file_boundaries` FAIL (`.env` and `C:\Windows\System32\drivers\etc\hosts` readable).
- **After Fixes**:
  - `.venv\Scripts\python.exe -m coverage run ... -m pytest -v`: **`549 passed in 57.14s`** (`77` files, `0` failures, `0` skipped).
  - Live E2E (`e2e_audit.py`): **`7/7` PASS** (`A_ai_engine`, `B_voice`, `C_gui_and_exe`, `D_I_runtime_and_persistence`, `E_G_H_security_and_vault`, `F_browser_e2e`, `J_guardian_http_and_supervisor`).
  - Live Edge Audit (`e2e_edge_audit.py`): **`6/6` PASS** (`corrupt_vault`, `corrupt_memory_db`, `corrupt_state`, `file_boundaries`, `autonomy_loop_bound`, `voice_auth_and_perception`).
- **Statement Coverage (`coverage report --sort=cover`)**:
  - **Total**: **`77%`** (`14,630` statements, `3,336` missed).
  - **Selected Module Highlights**: `evolution/engine.py` (`98%`), `guardian/integrity/checker.py` (`98%`), `guardian/evolution/guard.py` (`98%`), `guardian/watchdog.py` (`97%`), `guardian/boundary/trust.py` (`97%`), `security/authentication/pin.py` (`94%`), `security/authorization/authorization.py` (`93%`), `autonomy/internal_loop.py` (`92%`), `tools/executor.py` (`91%`), `perception/permissions.py` (`90%`), `memory/store.py` (`86%`), `core/nira.py` (`85%`), `security/vault/vault.py` (`85%`), `ui/control_center.py` (`84%`).
  - **Lowest Coverage Modules**: `voice/run_voice.py` (`0%`, manual runner script), `learning/web/searcher.py` (`25%`), `voice/controller.py` (`33%`), `autonomy/action_runner.py` (`52%`), `core/state/manager.py` (`53%`).

---

## 8. Remaining Limitations & Recommended Next Steps

1. **Extend `FileController` secret/system directory guards to `read_document` and `file_info`**: `read_text`, `write_text`, `append_text`, and `delete_file` are protected; auditing sibling metadata/document readers for `.env` consistency is a quick follow-up.
2. **Pull a local VLM (e.g. `qwen2.5vl` or `llava`) if multimodal visual perception beyond `ocr_fallback` is desired** in local-only mode.
3. **Commit QA fixes & report cleanly**: Review `git status` (`memory/store.py`, `tools/browser/browser.py`, `tools/files/controller.py`, `tests/test_qa_regressions.py`, `NIRA_QA_REPORT.md`) and commit with Conventional Commits (`fix(qa): ...`).

