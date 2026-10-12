
import pytest

from security.authorization.approval import (
    ApprovalManager,
    ApprovalStatus,
)


def test_new_request_is_pending():
    manager = ApprovalManager()

    request = manager.request(
        "browser.click",
        {"selector": "button.submit"},
    )

    stored = manager.get(request.request_id)
    assert stored.status == ApprovalStatus.PENDING
    assert stored.request_id == request.request_id


def test_request_can_be_approved_once():
    manager = ApprovalManager()
    request = manager.request("browser.click", {})

    manager.decide(request.request_id, approved=True)

    assert manager.get(request.request_id).status == ApprovalStatus.APPROVED

    with pytest.raises(ValueError):
        manager.decide(request.request_id, approved=False)


def test_request_can_be_rejected():
    manager = ApprovalManager()
    request = manager.request("browser.click", {})

    manager.decide(request.request_id, approved=False)

    assert manager.get(request.request_id).status == ApprovalStatus.REJECTED


def test_unknown_request_is_rejected():
    manager = ApprovalManager()

    with pytest.raises(KeyError):
        manager.decide("unknown-id", approved=True)


def test_requests_have_unique_ids():
    manager = ApprovalManager()

    first = manager.request("browser.click", {})
    second = manager.request("browser.click", {})

    assert first.request_id != second.request_id
