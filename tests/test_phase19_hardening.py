"""Phase 19 hardening, file boundary consistency, and coverage tests."""

from __future__ import annotations

from unittest.mock import MagicMock

from autonomy.action_runner import ActionRunner
from autonomy.planning import PlanStep
from core.events.bus import EventBus
from core.events.event import NiraEvent
from core.events.types import (
    ACTION_STARTED,
    LISTENING_STARTED,
    LISTENING_STOPPED,
    PROCESSING_STARTED,
    SPEAKING_STARTED,
    SPEAKING_STOPPED,
    STATE_CHANGED,
    THINKING_STARTED,
)
from core.state.manager import NiraStateManager
from core.state.state import NiraState
from tools.action import Action
from tools.files.controller import FileController
from tools.result import ToolResult


def test_file_controller_enforces_boundaries_across_all_methods(tmp_path):
    """Every FileController operation must block .env, data/vault, and Windows protected paths."""
    (tmp_path / ".env").write_text("SECRET=123\n", encoding="utf-8")
    (tmp_path / ".env.local").write_text("SECRET_LOCAL=456\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("SECRET=\n", encoding="utf-8")
    (tmp_path / "safe.txt").write_text("hello\n", encoding="utf-8")
    vault_file = tmp_path / "data" / "vault" / "vault.enc"
    vault_file.parent.mkdir(parents=True, exist_ok=True)
    vault_file.write_bytes(b"encrypted")

    fc = FileController(base_directory=str(tmp_path))

    for target in (".env", ".env.local", "data/vault/vault.enc", r"C:\Windows\System32\drivers\etc\hosts"):
        assert fc.read_text(target).success is False
        assert fc.read_document(target).success is False
        assert fc.file_info(target).success is False
        assert fc.write_text(target, "overwrite").success is False
        assert fc.append_text(target, "append").success is False
        assert fc.delete_file(target).success is False

    # list_directory must block vault/protected dirs and hide .env files
    assert fc.list_directory("data/vault").success is False
    assert fc.list_directory(r"C:\Windows").success is False
    listed = fc.list_directory(".")
    assert listed.success is True
    names = {item["name"] for item in listed.data["items"]}
    assert "safe.txt" in names
    assert ".env.example" in names
    assert ".env" not in names
    assert ".env.local" not in names


def test_action_runner_failure_approval_and_resume_paths():
    """ActionRunner must cleanly handle resolution failure, approval wait, resume, and exceptions."""
    resolver = MagicMock()
    executor = MagicMock()
    runner = ActionRunner(resolver=resolver, executor=executor)

    # 1. Resolution failure
    step1 = PlanStep(description="bad step")
    resolver.resolve.return_value = MagicMock(success=False, error="cannot resolve", action=None)
    res1 = runner.run(step1)
    assert res1.success is False
    assert "cannot resolve" in (res1.error or "")

    # 2. Resolution returned no action
    step2 = PlanStep(description="empty action")
    resolver.resolve.return_value = MagicMock(success=True, error=None, action=None)
    res2 = runner.run(step2)
    assert res2.success is False
    assert "no action" in (res2.error or "").lower()

    # 3. Approval required -> resume_approved success
    step3 = PlanStep(description="delete file")
    action3 = Action(tool_name="file.delete_file", arguments={"path": "x.txt"})
    resolver.resolve.return_value = MagicMock(success=True, action=action3)
    executor.execute_action.return_value = ToolResult(
        success=False,
        tool_name="file.delete_file",
        data={"authorization_status": "require_approval", "approval_request_id": "req-1"},
    )
    res3 = runner.run(step3)
    assert res3.success is False
    assert res3.waiting_for_approval is True
    assert step3.approval_request_id == "req-1"

    executor.execute_approved.return_value = ToolResult(
        success=True, tool_name="file.delete_file", verified=True
    )
    resumed = runner.resume_approved(step3)
    assert resumed.success is True
    assert step3.approval_request_id is None

    # 4. resume_approved guards
    no_req_step = PlanStep(description="no req")
    assert runner.resume_approved(no_req_step).success is False

    no_action_step = PlanStep(description="no action")
    no_action_step.set_approval_request("req-2")
    assert runner.resume_approved(no_action_step).success is False

    # 5. Exception handling during run and resume
    resolver.resolve.side_effect = RuntimeError("boom")
    res_err = runner.run(PlanStep(description="boom"))
    assert res_err.success is False
    assert "unexpectedly" in (res_err.error or "").lower()

    step4 = PlanStep(description="approved boom")
    step4.attach_action(action3)
    step4.set_approval_request("req-3")
    executor.execute_approved.side_effect = RuntimeError("exec boom")
    res_resume_err = runner.resume_approved(step4)
    assert res_resume_err.success is False
    assert "unexpectedly" in (res_resume_err.error or "").lower()


def test_state_manager_publishes_state_changes_for_lifecycle_events():
    """NiraStateManager must update state and emit STATE_CHANGED for all runtime lifecycle events."""
    bus = EventBus()
    state = NiraState()
    NiraStateManager(state=state, events=bus)

    observed = []
    bus.subscribe(STATE_CHANGED, lambda ev: observed.append(ev.data["current"]["mode"]))

    for ev_name in (
        LISTENING_STARTED,
        LISTENING_STOPPED,
        PROCESSING_STARTED,
        THINKING_STARTED,
        ACTION_STARTED,
        SPEAKING_STARTED,
        SPEAKING_STOPPED,
    ):
        bus.publish(NiraEvent(name=ev_name, data={}))

    assert len(observed) == 7
    assert state.mode == "idle"
