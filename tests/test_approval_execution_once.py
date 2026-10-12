
import pytest

from security.authorization.approval import (
    ApprovalManager,
    ApprovalStatus,
)


def test_executed_request_cannot_be_marked_executed_twice():
    manager = ApprovalManager()
    request = manager.request("browser.click", {})

    manager.decide(request.request_id, approved=True)
    manager.mark_executed(request.request_id)

    assert manager.get(request.request_id).status == ApprovalStatus.EXECUTED

    with pytest.raises(ValueError):
        manager.mark_executed(request.request_id)


def test_pending_request_cannot_be_marked_executed():
    manager = ApprovalManager()
    request = manager.request("browser.click", {})

    with pytest.raises(ValueError):
        manager.mark_executed(request.request_id)
