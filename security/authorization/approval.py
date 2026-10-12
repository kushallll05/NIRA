
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from typing import Any
from uuid import uuid4


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"


@dataclass
class ApprovalRequest:
    request_id: str
    tool_name: str
    arguments: dict[str, Any]
    status: ApprovalStatus = ApprovalStatus.PENDING
    reason: str = ""


class ApprovalManager:
    """Tracks explicit approval decisions for tool actions."""

    def __init__(self) -> None:
        self._requests: dict[str, ApprovalRequest] = {}

    def request(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        reason: str = "",
    ) -> ApprovalRequest:
        approval = ApprovalRequest(
            request_id=str(uuid4()),
            tool_name=tool_name,
            arguments=deepcopy(arguments),
            reason=reason,
        )
        self._requests[approval.request_id] = approval
        return deepcopy(approval)

    def get(self, request_id: str) -> ApprovalRequest | None:
        request = self._requests.get(request_id)
        return deepcopy(request) if request is not None else None

    def decide(
        self,
        request_id: str,
        approved: bool,
    ) -> ApprovalRequest:
        request = self._requests.get(request_id)

        if request is None:
            raise KeyError(f"Unknown approval request: {request_id}")

        if request.status != ApprovalStatus.PENDING:
            raise ValueError(
                "This approval request has already been decided."
            )

        request.status = (
            ApprovalStatus.APPROVED
            if approved
            else ApprovalStatus.REJECTED
        )
        return deepcopy(request)

    def mark_executed(self, request_id: str) -> ApprovalRequest:
        request = self._requests.get(request_id)

        if request is None:
            raise KeyError(f"Unknown approval request: {request_id}")

        if request.status != ApprovalStatus.APPROVED:
            raise ValueError(
                "Only approved requests can be marked as executed."
            )

        request.status = ApprovalStatus.EXECUTED
        return deepcopy(request)
