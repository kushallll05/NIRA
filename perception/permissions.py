"""Explicit, temporary, auditable permission gate for screen and camera access."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import threading
import time
from typing import Any

from core.events.event import NiraEvent
from core.events.types import (
    CAMERA_ACCESS_GRANTED,
    CAMERA_ACCESS_REVOKED,
    SCREEN_ACCESS_GRANTED,
    SCREEN_ACCESS_REVOKED,
)
from guardian.audit.logger import AuditLogger


class PerceptionModality(str, Enum):
    SCREEN = "screen"
    CAMERA = "camera"


@dataclass
class PermissionGrant:
    """Represents a temporary perception access grant."""

    modality: PerceptionModality
    granted_at: float
    expires_at: float
    duration_seconds: float
    reason: str = "Explicit user permission"


class PerceptionPermissionGate:
    """Enforces OFF-by-default, temporary, visible permission for screen & camera access."""

    MAX_DURATION_SECONDS = 600.0
    DEFAULT_DURATION_SECONDS = 120.0

    def __init__(
        self,
        events: Any | None = None,
        audit_logger: AuditLogger | None = None,
        clock=time.monotonic,
    ) -> None:
        self.events = events
        self.audit_logger = audit_logger or AuditLogger()
        self._clock = clock
        self._lock = threading.Lock()
        self._grants: dict[PerceptionModality, PermissionGrant] = {}

    @staticmethod
    def _normalize(modality: PerceptionModality | str) -> PerceptionModality:
        if isinstance(modality, PerceptionModality):
            return modality
        val = str(modality).strip().lower()
        for item in PerceptionModality:
            if item.value == val:
                return item
        raise ValueError(f"Unsupported perception modality: {modality}")

    def _emit_and_audit(
        self,
        modality: PerceptionModality,
        granted: bool,
        reason: str,
        duration_seconds: float = 0.0,
    ) -> None:
        if modality == PerceptionModality.SCREEN:
            event_name = SCREEN_ACCESS_GRANTED if granted else SCREEN_ACCESS_REVOKED
        else:
            event_name = CAMERA_ACCESS_GRANTED if granted else CAMERA_ACCESS_REVOKED

        payload = {
            "modality": modality.value,
            "active": granted,
            "reason": reason,
            "duration_seconds": duration_seconds,
        }
        self.audit_logger.log(
            event_type=event_name,
            component="PerceptionPermissionGate",
            risk_level="sensitive",
            data=payload,
        )
        if self.events is not None:
            self.events.publish(NiraEvent(name=event_name, data=payload))

    def grant(
        self,
        modality: PerceptionModality | str,
        duration_seconds: float | None = None,
        reason: str = "Explicit user authorization",
    ) -> PermissionGrant:
        """Temporarily grant access for screen or camera (never permanent)."""
        mod = self._normalize(modality)
        dur = self.DEFAULT_DURATION_SECONDS if duration_seconds is None else float(duration_seconds)
        if dur <= 0:
            raise ValueError("duration_seconds must be positive.")
        dur = min(dur, self.MAX_DURATION_SECONDS)

        now = self._clock()
        grant_obj = PermissionGrant(
            modality=mod,
            granted_at=now,
            expires_at=now + dur,
            duration_seconds=dur,
            reason=reason,
        )
        with self._lock:
            self._grants[mod] = grant_obj

        self._emit_and_audit(mod, granted=True, reason=reason, duration_seconds=dur)
        return grant_obj

    def revoke(
        self,
        modality: PerceptionModality | str,
        reason: str = "Access revoked",
    ) -> bool:
        """Immediately revoke access for a modality."""
        mod = self._normalize(modality)
        with self._lock:
            existed = self._grants.pop(mod, None) is not None
        if existed:
            self._emit_and_audit(mod, granted=False, reason=reason)
        return existed

    def revoke_all(self, reason: str = "All perception access revoked") -> None:
        """Revoke both screen and camera permissions immediately."""
        for mod in PerceptionModality:
            self.revoke(mod, reason=reason)

    def is_allowed(self, modality: PerceptionModality | str) -> bool:
        """Check whether modality currently has an unexpired explicit grant."""
        mod = self._normalize(modality)
        expired_now = False
        with self._lock:
            grant_obj = self._grants.get(mod)
            if grant_obj is None:
                return False
            if self._clock() >= grant_obj.expires_at:
                self._grants.pop(mod, None)
                expired_now = True
            else:
                return True

        if expired_now:
            self._emit_and_audit(mod, granted=False, reason="Temporary grant expired")
        return False

    def remaining_seconds(self, modality: PerceptionModality | str) -> float:
        mod = self._normalize(modality)
        if not self.is_allowed(mod):
            return 0.0
        with self._lock:
            grant_obj = self._grants.get(mod)
            if grant_obj is None:
                return 0.0
            return max(0.0, grant_obj.expires_at - self._clock())

    def status(self) -> dict[str, dict[str, Any]]:
        """Return active status and remaining seconds for all perception modalities."""
        result: dict[str, dict[str, Any]] = {}
        for mod in PerceptionModality:
            active = self.is_allowed(mod)
            with self._lock:
                grant_obj = self._grants.get(mod)
            rem = max(0.0, grant_obj.expires_at - self._clock()) if (active and grant_obj) else 0.0
            result[mod.value] = {
                "active": active,
                "remaining_seconds": round(rem, 1),
                "reason": grant_obj.reason if (active and grant_obj) else "",
            }
        return result

