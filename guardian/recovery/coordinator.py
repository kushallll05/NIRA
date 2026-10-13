from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable


class FailureCategory(str, Enum):
    TRANSIENT = "transient"
    COMPONENT_ERROR = "component_error"
    STATE_CORRUPTION = "state_corruption"
    INTEGRITY_VIOLATION = "integrity_violation"
    SECURITY_VIOLATION = "security_violation"
    UNKNOWN = "unknown"


class RecoveryAction(str, Enum):
    RETRY = "retry"
    REINITIALIZE = "reinitialize"
    RESTORE_STATE = "restore_state"
    ALTERNATIVE_STRATEGY = "alternative_strategy"
    EMERGENCY_STOP = "emergency_stop"


@dataclass
class RecoveryDecision:
    action: RecoveryAction
    category: FailureCategory
    component: str
    attempt: int
    max_attempts: int
    reason: str


class RecoveryCoordinator:
    TRANSIENT_PATTERNS = [
        r"timeout",
        r"connection\s+reset",
        r"temporarily\s+unavailable",
        r"rate\s+limit",
        r"503",
        r"504",
        r"network\s+unreachable",
    ]

    CORRUPTION_PATTERNS = [
        r"corrupt",
        r"malformed",
        r"database\s+disk\s+image\s+is\s+malformed",
        r"invalid\s+snapshot",
        r"jsondecodeerror",
    ]

    def __init__(
        self,
        max_retries: int = 3,
        max_reinitializations: int = 2,
    ) -> None:
        self.max_retries = max_retries
        self.max_reinitializations = max_reinitializations
        self._retry_counts: dict[str, int] = {}
        self._reinit_counts: dict[str, int] = {}
        self._reinit_handlers: dict[str, Callable[[], bool]] = {}

    def register_reinit_handler(self, component: str, handler: Callable[[], bool]) -> None:
        self._reinit_handlers[component] = handler

    def classify_failure(self, error: Exception | str) -> FailureCategory:
        err_str = str(error).lower()
        if any(re.search(pat, err_str) for pat in self.CORRUPTION_PATTERNS):
            return FailureCategory.STATE_CORRUPTION
        if any(re.search(pat, err_str) for pat in self.TRANSIENT_PATTERNS):
            return FailureCategory.TRANSIENT
        if "integrity" in err_str or "checksum" in err_str:
            return FailureCategory.INTEGRITY_VIOLATION
        if "denied" in err_str or "forbidden" in err_str or "security" in err_str:
            return FailureCategory.SECURITY_VIOLATION
        if "disconnected" in err_str or "not running" in err_str or "crashed" in err_str:
            return FailureCategory.COMPONENT_ERROR
        return FailureCategory.UNKNOWN

    def evaluate(self, component: str, error: Exception | str) -> RecoveryDecision:
        category = self.classify_failure(error)

        if category == FailureCategory.INTEGRITY_VIOLATION:
            return RecoveryDecision(
                action=RecoveryAction.EMERGENCY_STOP,
                category=category,
                component=component,
                attempt=1,
                max_attempts=1,
                reason=f"Integrity violation detected in {component}.",
            )

        if category == FailureCategory.SECURITY_VIOLATION:
            return RecoveryDecision(
                action=RecoveryAction.EMERGENCY_STOP,
                category=category,
                component=component,
                attempt=1,
                max_attempts=1,
                reason=f"Security policy violation in {component}.",
            )

        if category == FailureCategory.STATE_CORRUPTION:
            return RecoveryDecision(
                action=RecoveryAction.RESTORE_STATE,
                category=category,
                component=component,
                attempt=1,
                max_attempts=1,
                reason=f"Persistent state corruption in {component}.",
            )

        if category == FailureCategory.TRANSIENT:
            current = self._retry_counts.get(component, 0) + 1
            self._retry_counts[component] = current
            if current <= self.max_retries:
                return RecoveryDecision(
                    action=RecoveryAction.RETRY,
                    category=category,
                    component=component,
                    attempt=current,
                    max_attempts=self.max_retries,
                    reason=f"Transient failure (attempt {current}/{self.max_retries}).",
                )
            return RecoveryDecision(
                action=RecoveryAction.ALTERNATIVE_STRATEGY,
                category=category,
                component=component,
                attempt=current,
                max_attempts=self.max_retries,
                reason=f"Transient retry budget exhausted for {component}.",
            )

        if category in (FailureCategory.COMPONENT_ERROR, FailureCategory.UNKNOWN):
            current = self._reinit_counts.get(component, 0) + 1
            self._reinit_counts[component] = current
            if current <= self.max_reinitializations:
                return RecoveryDecision(
                    action=RecoveryAction.REINITIALIZE,
                    category=category,
                    component=component,
                    attempt=current,
                    max_attempts=self.max_reinitializations,
                    reason=f"Reinitializing {component} (attempt {current}/{self.max_reinitializations}).",
                )
            return RecoveryDecision(
                action=RecoveryAction.EMERGENCY_STOP,
                category=category,
                component=component,
                attempt=current,
                max_attempts=self.max_reinitializations,
                reason=f"Recovery budget exhausted for {component}.",
            )

        return RecoveryDecision(
            action=RecoveryAction.EMERGENCY_STOP,
            category=category,
            component=component,
            attempt=1,
            max_attempts=1,
            reason="Unrecoverable failure.",
        )

    def execute_recovery(self, decision: RecoveryDecision) -> bool:
        if decision.action == RecoveryAction.REINITIALIZE:
            handler = self._reinit_handlers.get(decision.component)
            if handler is not None:
                try:
                    return bool(handler())
                except Exception:
                    return False
        return False

    def reset(self, component: str) -> None:
        self._retry_counts.pop(component, None)
        self._reinit_counts.pop(component, None)
