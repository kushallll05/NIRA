"""PIN-based authentication with salted PBKDF2 hashing and rate-limited lockout."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
import time
from typing import Any


class PinAuthenticator:
    """Manages master PIN setup, verification, and rate-limiting lockout."""

    DEFAULT_ITERATIONS = 100_000
    DEFAULT_MAX_ATTEMPTS = 5
    DEFAULT_LOCKOUT_SECONDS = 60.0

    def __init__(
        self,
        salt: bytes | None = None,
        pin_hash: str | None = None,
        iterations: int = DEFAULT_ITERATIONS,
        max_attempts: int = DEFAULT_MAX_ATTEMPTS,
        lockout_duration_seconds: float = DEFAULT_LOCKOUT_SECONDS,
    ) -> None:
        self.salt = salt
        self.pin_hash = pin_hash
        self.iterations = iterations
        self.max_attempts = max_attempts
        self.lockout_duration_seconds = lockout_duration_seconds
        self.failed_attempts = 0
        self.locked_until = 0.0

    @property
    def is_initialized(self) -> bool:
        """Returns True if a master PIN has been configured."""
        return self.pin_hash is not None and self.salt is not None

    def is_locked_out(self) -> bool:
        """Returns True if the authenticator is currently locked out."""
        if self.locked_until > time.time():
            return True
        if self.locked_until > 0.0 and time.time() >= self.locked_until:
            # Lockout expired, reset lockout state
            self.locked_until = 0.0
            self.failed_attempts = 0
        return False

    def remaining_lockout_seconds(self) -> float:
        """Returns the remaining lockout time in seconds, or 0.0 if not locked."""
        now = time.time()
        if self.locked_until > now:
            return round(self.locked_until - now, 1)
        return 0.0

    def _hash_pin(self, pin: str, salt: bytes) -> str:
        """Derive a hex-encoded hash of the PIN using PBKDF2-HMAC-SHA256."""
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            pin.encode("utf-8"),
            salt,
            self.iterations,
        )
        return derived.hex()

    def setup_pin(self, pin: str) -> bool:
        """Set up the initial master PIN."""
        if not pin or not isinstance(pin, str):
            raise ValueError("PIN must be a non-empty string.")
        if len(pin) < 4:
            raise ValueError("PIN must be at least 4 characters long.")

        self.salt = secrets.token_bytes(32)
        self.pin_hash = self._hash_pin(pin, self.salt)
        self.failed_attempts = 0
        self.locked_until = 0.0
        return True

    def change_pin(self, old_pin: str, new_pin: str) -> bool:
        """Change master PIN if current PIN is verified."""
        if not self.is_initialized:
            raise RuntimeError("Authenticator is not initialized. Use setup_pin() first.")
        if not self.verify(old_pin):
            return False
        return self.setup_pin(new_pin)

    def verify(self, pin: str) -> bool:
        """Verify the candidate PIN with rate-limiting and timing-safe comparison."""
        if not self.is_initialized:
            return False

        if self.is_locked_out():
            return False

        if not pin or not isinstance(pin, str):
            self._record_failure()
            return False

        assert self.salt is not None
        assert self.pin_hash is not None

        candidate_hash = self._hash_pin(pin, self.salt)
        if hmac.compare_digest(candidate_hash, self.pin_hash):
            self.failed_attempts = 0
            self.locked_until = 0.0
            return True

        self._record_failure()
        return False

    def _record_failure(self) -> None:
        """Record a failed PIN verification and trigger lockout if limit reached."""
        self.failed_attempts += 1
        if self.failed_attempts >= self.max_attempts:
            self.locked_until = time.time() + self.lockout_duration_seconds

    def reset_lockout(self) -> None:
        """Manually reset the lockout counter."""
        self.failed_attempts = 0
        self.locked_until = 0.0

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration and state."""
        return {
            "salt_hex": self.salt.hex() if self.salt else None,
            "pin_hash": self.pin_hash,
            "iterations": self.iterations,
            "max_attempts": self.max_attempts,
            "lockout_duration_seconds": self.lockout_duration_seconds,
            "failed_attempts": self.failed_attempts,
            "locked_until": self.locked_until,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PinAuthenticator:
        """Construct authenticator from serialized data."""
        salt_hex = data.get("salt_hex")
        salt = bytes.fromhex(salt_hex) if salt_hex else None
        auth = cls(
            salt=salt,
            pin_hash=data.get("pin_hash"),
            iterations=data.get("iterations", cls.DEFAULT_ITERATIONS),
            max_attempts=data.get("max_attempts", cls.DEFAULT_MAX_ATTEMPTS),
            lockout_duration_seconds=data.get(
                "lockout_duration_seconds", cls.DEFAULT_LOCKOUT_SECONDS
            ),
        )
        auth.failed_attempts = data.get("failed_attempts", 0)
        auth.locked_until = data.get("locked_until", 0.0)
        return auth

    def save_to_file(self, path: str | Path) -> None:
        """Save authentication state to file."""
        file_path = Path(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load_from_file(cls, path: str | Path) -> PinAuthenticator:
        """Load authentication state from file, or return uninitialized if file missing."""
        file_path = Path(path)
        if not file_path.exists():
            return cls()
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return cls.from_dict(data)

