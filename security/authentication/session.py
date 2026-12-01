"""Time-bounded authenticated session management."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from security.authentication.pin import PinAuthenticator


class AuthSession:
    """Tracks authenticated session status with inactivity timeout."""

    DEFAULT_TTL_SECONDS = 300.0  # 5 minutes

    def __init__(
        self,
        authenticator: PinAuthenticator,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
    ) -> None:
        self.authenticator = authenticator
        self.ttl_seconds = ttl_seconds
        self._authenticated = False
        self._last_active_time = 0.0

    @property
    def is_authenticated(self) -> bool:
        """Check if session is currently valid and unexpired."""
        if not self._authenticated:
            return False
        if time.time() - self._last_active_time > self.ttl_seconds:
            # Session expired
            self._authenticated = False
            return False
        return True

    def authenticate(self, pin: str) -> bool:
        """Attempt to authenticate with the provided PIN."""
        if self.authenticator.verify(pin):
            self._authenticated = True
            self._last_active_time = time.time()
            return True
        return False

    def touch(self) -> None:
        """Extend the session activity timestamp if authenticated."""
        if self.is_authenticated:
            self._last_active_time = time.time()

    def grant_verified_session(self) -> None:
        """Mark session authenticated after an external OS-verified fallback (e.g., Windows Hello)."""
        self._authenticated = True
        self._last_active_time = time.time()

    def invalidate(self) -> None:
        """Explicitly end the authenticated session."""
        self._authenticated = False
        self._last_active_time = 0.0

    @property
    def remaining_seconds(self) -> float:
        """Return the number of seconds remaining before the session expires."""
        if not self.is_authenticated:
            return 0.0
        remaining = self.ttl_seconds - (time.time() - self._last_active_time)
        return max(0.0, round(remaining, 1))

