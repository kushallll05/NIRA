"""Tests for Phase 14 Evolution Engine."""

from __future__ import annotations

from pathlib import Path
import pytest

from core.nira import NiraCore
from evolution.engine import EvolutionEngine
from evolution.models import EvolutionPlan
from evolution.sandbox.workspace import SandboxWorkspace
from evolution.testing.runner import SandboxTestRunner
from evolution.versions.registry import VersionRegistry
from guardian.evolution.guard import EvolutionGuard
from guardian.evolution.journal import EvolutionJournal
from guardian.updater import UpdateManager
from memory.store import MemoryStore


class DummyModel:
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "ok"


def _make_engine(tmp_path: Path) -> EvolutionEngine:
    journal = EvolutionJournal()
    guard = EvolutionGuard(journal=journal)
    updater = UpdateManager(backup_root=tmp_path / "backups", evolution_guard=guard)
    sandbox = SandboxWorkspace(sandbox_root=tmp_path / "sandbox")
    registry = VersionRegistry(registry_path=tmp_path / "versions.json")
    return EvolutionEngine(
        evolution_guard=guard,
        update_manager=updater,
        sandbox=sandbox,
        test_runner=SandboxTestRunner(timeout_seconds=15.0),
        version_registry=registry,
        project_root=tmp_path,
    )


def test_detect_missing_capability():
    assert EvolutionEngine.detect_missing_capability("analyze this csv file", ["read_file"]) == "csv_analyzer"
    assert EvolutionEngine.detect_missing_capability("analyze this csv file", ["csv_analyzer"]) is None


def test_evolution_sandbox_test_failure_never_touches_live_files(tmp_path):
    engine = _make_engine(tmp_path)
    live_file = tmp_path / "my_tool.py"
    live_file.write_text("VALUE = 1\n", encoding="utf-8")

    spec = engine.define_capability(
        name="bad_tool",
        description="Broken capability",
        reason="Test failure isolation",
        target_files=[str(live_file)],
    )
    plan = EvolutionPlan(
        spec=spec,
        changes={str(live_file): "VALUE = 999\n"},
        test_files={
            "test_bad.py": "from my_tool import VALUE\ndef test_val():\n    assert VALUE == 2\n"
        },
    )

    result = engine.evolve(plan)
    assert result.status == "failed_tests"
    assert result.tests_passed is False
    # Live file must remain untouched!
    assert live_file.read_text(encoding="utf-8") == "VALUE = 1\n"
    assert len(engine.version_registry.list_versions()) == 1
    assert engine.version_registry.list_versions()[0].status == "failed_tests"


def test_evolution_rejects_protected_components_and_unsafe_code(tmp_path):
    engine = _make_engine(tmp_path)

    # 1. Protected path without elevated approval
    spec1 = engine.define_capability(
        name="guard_tweak",
        description="Modify guardian",
        reason="Attempted protected edit",
        target_files=["guardian/watchdog.py"],
    )
    plan1 = EvolutionPlan(
        spec=spec1,
        changes={"guardian/watchdog.py": "# modified\n"},
    )
    res1 = engine.evolve(plan1, custom_test_runner=lambda _: True, elevated_approval=False)
    assert res1.status == "rejected"
    assert res1.security_approved is False
    assert "elevated authorization" in res1.security_reason.lower()

    # 2. Unsafe code pattern (os.system)
    target = tmp_path / "unsafe_mod.py"
    spec2 = engine.define_capability(
        name="unsafe_cap",
        description="Uses os.system",
        reason="Test static security review",
        target_files=[str(target)],
    )
    plan2 = EvolutionPlan(
        spec=spec2,
        changes={str(target): "import os\ndef run():\n    os.system('whoami')\n"},
    )
    res2 = engine.evolve(plan2, custom_test_runner=lambda _: True, elevated_approval=False)
    assert res2.status == "rejected"
    assert res2.security_approved is False
    assert "unsafe pattern" in res2.security_reason.lower()
    assert not target.exists()


def test_evolution_full_pytest_sandbox_deploy_and_manual_rollback(tmp_path):
    engine = _make_engine(tmp_path)
    target = tmp_path / "greeter.py"
    target.write_text("def greet():\n    return 'v1'\n", encoding="utf-8")

    spec = engine.define_capability(
        name="greeter_v2",
        description="Upgrade greeter to v2",
        reason="User requested v2 greeting",
        target_files=[str(target)],
        dependencies=[],
    )
    plan = EvolutionPlan(
        spec=spec,
        changes={str(target): "def greet():\n    return 'v2'\n"},
        test_files={
            "test_greeter.py": "from greeter import greet\ndef test_greet():\n    assert greet() == 'v2'\n"
        },
    )

    result = engine.evolve(plan, health_check=lambda: True)
    assert result.status == "deployed"
    assert result.tests_passed is True
    assert result.security_approved is True
    assert result.rolled_back is False
    assert target.read_text(encoding="utf-8") == "def greet():\n    return 'v2'\n"

    # Verify version registry metadata
    entry = engine.version_registry.get_version(result.version)
    assert entry is not None
    assert entry.capability_name == "greeter_v2"
    assert entry.status == "deployed"

    # Manual rollback restores v1
    assert engine.rollback_version(result.version) is True
    assert target.read_text(encoding="utf-8") == "def greet():\n    return 'v1'\n"
    assert engine.version_registry.get_version(result.version).rolled_back is True


def test_evolution_auto_rollback_on_health_check_failure(tmp_path):
    engine = _make_engine(tmp_path)
    target = tmp_path / "calc.py"
    target.write_text("def add(a, b): return a + b\n", encoding="utf-8")

    spec = engine.define_capability(
        name="calc_v2",
        description="Broken runtime health",
        reason="Test health-check rollback",
        target_files=[str(target)],
    )
    plan = EvolutionPlan(
        spec=spec,
        changes={str(target): "def add(a, b): return a - b\n"},
    )

    result = engine.evolve(
        plan,
        custom_test_runner=lambda _: True,
        health_check=lambda: False,
    )
    assert result.status == "rolled_back"
    assert result.rolled_back is True
    assert target.read_text(encoding="utf-8") == "def add(a, b): return a + b\n"


def test_nira_core_evolution_blocked_in_safe_mode_and_emergency_stop(tmp_path):
    store = MemoryStore(database_path=str(tmp_path / "mem.db"))
    core_safe = NiraCore(model=DummyModel(), memory_store=store, safe_mode=True)
    spec = core_safe.evolution_engine.define_capability("t", "d", "r")
    res_safe = core_safe.evolution_engine.evolve(EvolutionPlan(spec=spec, changes={}))
    assert res_safe.status == "blocked"
    assert "safe mode" in res_safe.error.lower()

    core_normal = NiraCore(model=DummyModel(), memory_store=store, safe_mode=False)
    core_normal.emergency_stop("Test stop")
    res_stop = core_normal.evolution_engine.evolve(EvolutionPlan(spec=spec, changes={}))
    assert res_stop.status == "blocked"
    assert "emergency stop" in res_stop.error.lower()
