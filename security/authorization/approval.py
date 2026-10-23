
import time
from copy import deepcopy
from dataclasses import dataclass, field
from enum import Enum
from typing import Any
from uuid import uuid4


class ApprovalStatus(str, Enum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    EXPIRED = "expired"
    REVOKED = "revoked"


@dataclass
class ApprovalRequest:
    request_id: str
    tool_name: str
    arguments: dict[str, Any]
    status: ApprovalStatus = ApprovalStatus.PENDING
    reason: str = ""
    created_at: float = field(default_factory=time.time)
    expires_at: float | None = None


class ApprovalManager:
    """Tracks explicit approval decisions for tool actions."""

    def __init__(self, default_ttl_seconds: float | None = None) -> None:
        self.default_ttl_seconds = default_ttl_seconds
        self._requests: dict[str, ApprovalRequest] = {}

    def _check_expiration(self, request: ApprovalRequest) -> None:
        if (
            request.status == ApprovalStatus.PENDING
            and request.expires_at is not None
            and time.time() > request.expires_at
        ):
            request.status = ApprovalStatus.EXPIRED

    def request(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        reason: str = "",
        ttl_seconds: float | None = None,
    ) -> ApprovalRequest:
        now = time.time()
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl_seconds
        expires_at = (now + ttl) if ttl is not None else None

        approval = ApprovalRequest(
            request_id=str(uuid4()),
            tool_name=tool_name,
            arguments=deepcopy(arguments),
            reason=reason,
            created_at=now,
            expires_at=expires_at,
        )
        self._requests[approval.request_id] = approval
        return deepcopy(approval)

        
        if ttl_seconds is not None and ttl_seconds <= 0:
            raise ValueError("TTL must be greater than zero.")

        if (
            ttl_seconds is None
            and self.default_ttl_seconds is not None
            and self.default_ttl_seconds <= 0
        ):
            raise ValueError("Default TTL must be greater than zero.")


    def get(self, request_id: str) -> ApprovalRequest | None:
        request = self._requests.get(request_id)
        if request is None:
            return None
        self._check_expiration(request)
        return deepcopy(request)

    def decide(
        self,
        request_id: str,
        approved: bool,
    ) -> ApprovalRequest:
        request = self._requests.get(request_id)

        if request is None:
            raise KeyError(f"Unknown approval request: {request_id}")

        self._check_expiration(request)

        if request.status != ApprovalStatus.PENDING:
            raise ValueError(
                f"This approval request has already been decided or closed ({request.status.value})."
            )

        request.status = (
            ApprovalStatus.APPROVED
            if approved
            else ApprovalStatus.REJECTED
        )
        return deepcopy(request)

    def revoke(self, request_id: str) -> ApprovalRequest:
        request = self._requests.get(request_id)
        if request is None:
            raise KeyError(f"Unknown approval request: {request_id}")

        if request.status in (ApprovalStatus.EXECUTED, ApprovalStatus.REJECTED):
            raise ValueError(f"Cannot revoke an already {request.status.value} request.")

        request.status = ApprovalStatus.REVOKED
        return deepcopy(request)

    def cancel_all_pending(self) -> int:
        count = 0
        for request in self._requests.values():
            if request.status == ApprovalStatus.PENDING:
                request.status = ApprovalStatus.REVOKED
                count += 1
        return count

    def mark_executed(self, request_id: str) -> ApprovalRequest:
        request = self._requests.get(request_id)

        if request is None:
            raise KeyError(f"Unknown approval request: {request_id}")

        self._check_expiration(request)

        if request.status != ApprovalStatus.APPROVED:
            raise ValueError(
                f"Only approved requests can be marked as executed (current: {request.status.value})."
            )

        request.status = ApprovalStatus.EXECUTED
        return deepcopy(request)

