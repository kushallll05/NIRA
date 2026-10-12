
import pytest

from core.nira import NiraCore
from security.authorization.approval import (
    ApprovalManager,
    ApprovalStatus,
)


def make_core_without_initializing():
    core = NiraCore.__new__(NiraCore)
    core.tool_executor = type("ExecutorHolder", (), {})()
    core.tool_executor.approval_manager = ApprovalManager()
    return core


def test_get_pending_approvals_returns_pending_only():
    core = make_core_without_initializing()

    pending = core.tool_executor.approval_manager.request(
        "browser.click",
        {"selector": "button"},
    )
    rejected = core.tool_executor.approval_manager.request(
        "browser.type",
        {"selector": "input", "text": "hello"},
    )
    core.tool_executor.approval_manager.decide(
        rejected.request_id,
        approved=False,
    )

    results = core.get_pending_approvals()

    assert [item.request_id for item in results] == [pending.request_id]


def test_reject_action_rejects_pending_request():
    core = make_core_without_initializing()
    request = core.tool_executor.approval_manager.request(
        "browser.click",
        {"selector": "button"},
    )

    result = core.reject_action(request.request_id)

    assert result.status == ApprovalStatus.REJECTED


def test_reject_action_unknown_id_raises():
    core = make_core_without_initializing()

    with pytest.raises(KeyError):
        core.reject_action("unknown")
