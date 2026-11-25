"""Tests for Phase 13 Guardian: Safe Mode, UpdateManager, and External Supervisor."""

from __future__ import annotations

import json
import time
from unittest.mock import MagicMock

import pytest

from autonomy.controller import AutonomyLevel
from core.nira import NiraCore
from guardian.supervisor import GuardianSupervisor, SupervisorConfig, write_heartbeat
from guardian.updater import UpdateManager
from memory.store import MemoryStore


class DummyModel:
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "ok"


# --- 1. Safe Mode Tests ---

def test_nira_core_safe_mode_disables_initiative_and_sets_manual_autonomy(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "mem.db"))
    core = NiraCore(model=DummyModel(), memory_store=store, safe_mode=True)

    assert core.safe_mode is True
    assert core.autonomy_controller.level == AutonomyLevel.MANUAL
    assert core.initiative_engine is None
    assert core.guardian.safe_mode is True

    status = core.guardian_status()
    assert status["safe_mode"] is True
    assert "safe mode" in status["safe_mode_reason"].lower()


def test_guardian_enter_and_exit_safe_mode_events(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "mem.db"))
    core = NiraCore(model=DummyModel(), memory_store=store, safe_mode=False)

    events_seen = []
    core.events.subscribe("guardian.safe_mode", lambda e: events_seen.append(e.data))

    core.guardian.enter_safe_mode("Crash loop detected")
    assert core.guardian.safe_mode is True
    assert events_seen[-1] == {"active": True, "reason": "Crash loop detected"}

    core.guardian.exit_safe_mode()
    assert core.guardian.safe_mode is False
    assert events_seen[-1] == {"active": False, "reason": ""}


# --- 2. UpdateManager Checkpoint, Deploy & Auto-Rollback Tests ---

def test_update_manager_rejects_protected_files_without_approval(tmp_path):
    updater = UpdateManager(backup_root=tmp_path / "backups")
    record = updater.apply_update(
        update_id="upd-sec-01",
        changes={"guardian/watchdog.py": "# tampered"},
        elevated_approval=False,
    )
    assert record.status == "rejected"
    assert "elevated authorization" in record.error.lower()


def test_update_manager_deploys_when_tests_and_health_pass(tmp_path):
    target = tmp_path / "plugin.py"
    target.write_text("VERSION = 1\n", encoding="utf-8")

    updater = UpdateManager(backup_root=tmp_path / "backups")
    record = updater.apply_update(
        update_id="upd-001",
        changes={str(target): "VERSION = 2\n"},
        test_runner=lambda: True,
        health_check=lambda: True,
        description="Upgrade plugin to v2",
    )

    assert record.status == "deployed"
    assert record.tests_passed is True
    assert record.health_check_passed is True
    assert target.read_text(encoding="utf-8") == "VERSION = 2\n"
    assert (tmp_path / "backups" / "upd-001" / "manifest.json").is_file()


def test_update_manager_rolls_back_on_test_or_health_failure(tmp_path):
    existing = tmp_path / "module.py"
    existing.write_text("STATE = 'good'\n", encoding="utf-8")
    new_file = tmp_path / "extra.py"

    updater = UpdateManager(backup_root=tmp_path / "backups")

    # Fail during health_check -> should restore existing and delete new_file
    record = updater.apply_update(
        update_id="upd-002",
        changes={
            str(existing): "STATE = 'broken'\n",
            str(new_file): "# temporary new file\n",
        },
        test_runner=lambda: True,
        health_check=lambda: False,
    )

    assert record.status == "rolled_back"
    assert record.tests_passed is True
    assert record.health_check_passed is False
    assert existing.read_text(encoding="utf-8") == "STATE = 'good'\n"
    assert not new_file.exists()


# --- 3. External GuardianSupervisor Tests ---

def test_supervisor_restarts_on_crash_and_escalates_to_safe_mode(tmp_path, monkeypatch):
    hb_file = tmp_path / "hb.json"
    cfg = SupervisorConfig(
        command=["python", "main.py"],
        heartbeat_file=hb_file,
        heartbeat_timeout=10.0,
        max_restarts_in_window=1,
        restart_window_seconds=60.0,
    )
    supervisor = GuardianSupervisor(config=cfg)

    launched_cmds = []

    def fake_popen(cmd, env=None):
        launched_cmds.append((list(cmd), dict(env or {})))
        proc = MagicMock()
        proc.pid = 1000 + len(launched_cmds)
        # Simulate process crashed with exit code 1
        proc.poll.return_value = 1
        return proc

    monkeypatch.setattr("guardian.supervisor.subprocess.Popen", fake_popen)

    # Cycle 1: starts child
    assert supervisor.step() == "started"
    assert supervisor.in_safe_mode is False

    # Cycle 2: child exited with 1 -> normal restart (1st restart <= max 1)
    assert supervisor.step() == "restarted"
    assert supervisor.in_safe_mode is False

    # Cycle 3: child exited with 1 again -> exceeds max_restarts_in_window -> safe mode!
    assert supervisor.step() == "restarted_safe_mode"
    assert supervisor.in_safe_mode is True
    last_cmd, last_env = launched_cmds[-1]
    assert "--safe-mode" in last_cmd
    assert last_env.get("NIRA_SAFE_MODE") == "1"


def test_supervisor_terminates_frozen_child_on_stale_heartbeat(tmp_path, monkeypatch):
    hb_file = tmp_path / "hb.json"
    # Write a stale heartbeat from 30s ago
    hb_file.write_text(json.dumps({"pid": 999, "timestamp": time.time() - 30.0}), encoding="utf-8")

    cfg = SupervisorConfig(
        command=["python", "main.py"],
        heartbeat_file=hb_file,
        heartbeat_timeout=5.0,
    )
    supervisor = GuardianSupervisor(config=cfg)

    procs = []

    def fake_popen(cmd, env=None):
        proc = MagicMock()
        proc.pid = 2000 + len(procs)
        proc.poll.return_value = None  # Still running (hung)
        procs.append(proc)
        return proc

    monkeypatch.setattr("guardian.supervisor.subprocess.Popen", fake_popen)

    assert supervisor.step() == "started"
    status = supervisor.step()
    assert status == "restarted"
    procs[0].terminate.assert_called_once()


def test_write_heartbeat_creates_valid_json(tmp_path):
    hb_file = tmp_path / "hb.json"
    write_heartbeat(hb_file)
    data = json.loads(hb_file.read_text(encoding="utf-8"))
    assert "pid" in data and isinstance(data["pid"], int)
    assert "timestamp" in data and isinstance(data["timestamp"], float)


def test_safe_mode_blocks_non_safe_tools_in_executor(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "mem.db"))
    core = NiraCore(model=DummyModel(), memory_store=store, safe_mode=True)

    # Pick a controlled/sensitive tool from registry (e.g. write_file or run_command if present)
    non_safe_tool = None
    for tool in core.tool_registry.list_tools():
        if getattr(tool, "risk_level", "safe") != "safe":
            non_safe_tool = tool.name
            break

    assert non_safe_tool is not None
    res = core.tool_executor.execute(non_safe_tool, {})
    assert res.success is False
    assert "safe mode" in res.error.lower()
    assert res.data.get("authorization_status") == "safe_mode_blocked"


def test_guardian_tick_writes_external_heartbeat_and_ui_dashboard(tmp_path):
    from core.events.event import NiraEvent
    from core.events.types import RUNTIME_TICK

    hb_file = tmp_path / "ext_hb.json"
    store = MemoryStore(database_path=str(tmp_path / "mem.db"))
    core = NiraCore(model=DummyModel(), memory_store=store, safe_mode=True)
    core.guardian._heartbeat_file = hb_file

    core.guardian._on_runtime_tick(NiraEvent(name=RUNTIME_TICK, data={}))
    assert hb_file.is_file()

    dash = core.get_security_dashboard()
    assert dash["health"]["safe_mode"] is True
    assert "recent_updates" in dash


