"""Phase 21 tests: Windows Hello fallback auth, OS Guardian watchdog, and Bridge mode wiring."""

from __future__ import annotations

from core.bridge import NiraCoreBridge
from core.events.types import VOICE_AUTH_VERIFIED
from core.nira import NiraCore
from guardian.os_watchdog import WindowsWatchdogManager
from memory.store import MemoryStore
from security.authentication.windows_hello import WindowsHelloAuthenticator


def test_windows_hello_fail_closed_and_core_unlock(tmp_path):
    """Windows Hello must fail closed when denied/errored and unlock AuthSession when verified."""
    denied_auth = WindowsHelloAuthenticator(consent_fn=lambda _msg: "canceled")
    assert denied_auth.is_available() is True
    assert denied_auth.verify().success is False

    err_auth = WindowsHelloAuthenticator(consent_fn=lambda _msg: (_ for _ in ()).throw(RuntimeError("ui err")))
    assert err_auth.verify().success is False

    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))
    events_seen = []
    core.events.subscribe(VOICE_AUTH_VERIFIED, lambda ev: events_seen.append(ev.data))

    core.windows_hello = WindowsHelloAuthenticator(consent_fn=lambda _msg: "verified")
    bridge = NiraCoreBridge(core=core)

    res = bridge.authenticate_windows_hello()
    assert res["success"] is True
    assert res["status"] == "verified"
    assert core.voice_auth_session.is_authenticated is True
    assert any(e.get("method") == "windows_hello" for e in events_seen)

    core.stop()


def test_windows_watchdog_manager_dry_run_and_commands(tmp_path):
    """WindowsWatchdogManager must build valid schtasks commands and never mutate OS in dry_run."""
    mgr = WindowsWatchdogManager(task_name="NIRA_Test_Watchdog", app_dir=tmp_path)
    reg = mgr.register(dry_run=True)
    assert reg.success is True
    assert reg.dry_run is True
    assert "schtasks" in reg.command[0].lower()
    assert "NIRA_Test_Watchdog" in reg.command
    assert "-m guardian.supervisor" in mgr.supervisor_command_line()

    unreg = mgr.unregister(dry_run=True)
    assert unreg.success is True
    assert "/Delete" in unreg.command

    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))
    bridge = NiraCoreBridge(core=core)
    status = bridge.get_os_watchdog_status()
    assert status["task_name"] == "NIRA_Guardian_Watchdog"
    assert isinstance(status["register_command"], list)
    core.stop()


def test_bridge_respects_multimodal_should_speak(tmp_path):
    """NiraCoreBridge must suppress speaking state when interaction_mode is silent or dnd."""
    core = NiraCore(memory_store=MemoryStore(database_path=str(tmp_path / "mem.db")))
    core.chat = lambda prompt: f"Echo: {prompt}"
    bridge = NiraCoreBridge(core=core)

    assert bridge.get_interaction_mode() == "normal"
    normal_res = bridge.process_command("hi")
    assert normal_res["state"] == "speaking"
    assert normal_res["should_speak"] is True

    mode_res = bridge.set_interaction_mode("silent")
    assert mode_res["success"] is True
    assert mode_res["should_speak"] is False

    silent_res = bridge.process_command("hi quietly")
    assert silent_res["state"] == "idle"
    assert silent_res["should_speak"] is False

    assert bridge.set_interaction_mode("bad_mode")["success"] is False
    core.stop()

