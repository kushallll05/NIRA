"""Secure Vault implementation for encrypted credentials, API keys, and sensitive tokens."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile
import time
from typing import Any

from security.authentication.pin import PinAuthenticator
from security.authentication.session import AuthSession
from security.vault.crypto import VaultCrypto


class SecureVault:
    """Manages encrypted secret storage protected by PIN authentication and DPAPI."""

    DEFAULT_VAULT_DIR = "data/vault"
    VAULT_FILE_NAME = "vault.enc"
    AUTH_META_FILE_NAME = "auth.meta"

    def __init__(
        self,
        vault_dir: str | Path | None = None,
        use_dpapi: bool = True,
        session_ttl_seconds: float = 300.0,
        events: Any | None = None,
    ) -> None:
        self.vault_dir = Path(vault_dir or self.DEFAULT_VAULT_DIR).resolve()
        self.use_dpapi = use_dpapi
        self.session_ttl_seconds = session_ttl_seconds
        self.events = events

        self.vault_file = self.vault_dir / self.VAULT_FILE_NAME
        self.auth_meta_file = self.vault_dir / self.AUTH_META_FILE_NAME

        # Ensure directory exists with restricted access
        self.vault_dir.mkdir(parents=True, exist_ok=True)

        # Load authenticator if exists
        self.authenticator = PinAuthenticator.load_from_file(self.auth_meta_file)
        self.session = AuthSession(
            authenticator=self.authenticator,
            ttl_seconds=self.session_ttl_seconds,
        )

        # In-memory decrypted cache (only populated while unlocked)
        self._secrets: dict[str, dict[str, Any]] | None = None
        self._active_pin: str | None = None

    @property
    def is_initialized(self) -> bool:
        """Returns True if the vault has been initialized with a master PIN."""
        return self.authenticator.is_initialized

    @property
    def is_locked(self) -> bool:
        """Returns True if the vault is currently locked."""
        return not self.session.is_authenticated or self._secrets is None

    def initialize(self, pin: str) -> bool:
        """Initialize the vault with a master PIN."""
        if self.is_initialized:
            raise RuntimeError("Vault is already initialized. Use change_pin() to update.")

        self.authenticator.setup_pin(pin)
        self.authenticator.save_to_file(self.auth_meta_file)

        # Initialize empty secrets file
        self._secrets = {}
        self._active_pin = pin
        self.session.authenticate(pin)
        self._save_encrypted_vault()

        self._emit("security.vault.initialized", {})
        return True

    def unlock(self, pin: str) -> bool:
        """Unlock the vault using the master PIN."""
        if not self.is_initialized:
            raise RuntimeError("Vault is not initialized. Call initialize(pin) first.")

        if not self.session.authenticate(pin):
            self._emit("security.vault.unlock_failed", {
                "remaining_lockout": self.authenticator.remaining_lockout_seconds(),
            })
            return False

        self._active_pin = pin
        try:
            self._load_encrypted_vault(pin)
            self._emit("security.vault.unlocked", {})
            return True
        except Exception as e:
            self.lock()
            raise RuntimeError(f"Failed to decrypt vault: {e}") from e

    def lock(self) -> None:
        """Lock the vault and wipe decrypted secrets and active PIN from memory."""
        self._secrets = None
        self._active_pin = None
        self.session.invalidate()
        self._emit("security.vault.locked", {})

    def _require_unlocked(self) -> None:
        """Ensure the vault is currently unlocked and session active."""
        if self.is_locked:
            raise PermissionError("Vault is locked. Unlock with master PIN first.")
        self.session.touch()

    def store_secret(
        self,
        key: str,
        value: str,
        category: str = "general",
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """Store an encrypted secret entry."""
        self._require_unlocked()
        assert self._secrets is not None

        if not key or not isinstance(key, str):
            raise ValueError("Secret key must be a non-empty string.")
        if not isinstance(value, str):
            raise ValueError("Secret value must be a string.")

        now_iso = datetime.now(timezone.utc).isoformat()
        existing = self._secrets.get(key)
        created_at = existing["created_at"] if existing else now_iso

        self._secrets[key] = {
            "value": value,
            "category": category,
            "created_at": created_at,
            "updated_at": now_iso,
            "metadata": metadata or {},
        }

        self._save_encrypted_vault()
        self._emit("security.vault.secret_stored", {"key": key, "category": category})
        return True

    def get_secret(self, key: str) -> str | None:
        """Retrieve a secret value if unlocked."""
        self._require_unlocked()
        assert self._secrets is not None

        entry = self._secrets.get(key)
        if entry is None:
            return None
        return entry.get("value")

    def has_secret(self, key: str) -> bool:
        """Check if a secret exists without reading it."""
        self._require_unlocked()
        assert self._secrets is not None
        return key in self._secrets

    def delete_secret(self, key: str) -> bool:
        """Delete a secret entry."""
        self._require_unlocked()
        assert self._secrets is not None

        if key not in self._secrets:
            return False

        del self._secrets[key]
        self._save_encrypted_vault()
        self._emit("security.vault.secret_deleted", {"key": key})
        return True

    def list_secrets(self) -> list[dict[str, Any]]:
        """List metadata of all stored secrets without exposing their values."""
        self._require_unlocked()
        assert self._secrets is not None

        results = []
        for key, entry in sorted(self._secrets.items()):
            results.append({
                "key": key,
                "category": entry.get("category", "general"),
                "created_at": entry.get("created_at"),
                "updated_at": entry.get("updated_at"),
                "metadata": entry.get("metadata", {}),
            })
        return results

    def change_pin(self, old_pin: str, new_pin: str) -> bool:
        """Change master PIN and re-encrypt the vault."""
        if not self.is_initialized:
            raise RuntimeError("Vault is not initialized.")

        # If locked, unlock first
        if self.is_locked:
            if not self.unlock(old_pin):
                return False
        elif not self.authenticator.verify(old_pin):
            return False

        assert self._secrets is not None

        # Update PIN authenticator
        if not self.authenticator.setup_pin(new_pin):
            return False
        self.authenticator.save_to_file(self.auth_meta_file)

        # Re-encrypt vault with new PIN
        self._active_pin = new_pin
        self.session.authenticate(new_pin)
        self._save_encrypted_vault()

        self._emit("security.vault.pin_changed", {})
        return True

    def _save_encrypted_vault(self) -> None:
        """Encrypt and atomically save secrets to disk."""
        if self._secrets is None or not self._active_pin:
            raise RuntimeError("Cannot save vault: vault is locked.")

        assert self.authenticator.salt is not None
        raw_json = json.dumps(self._secrets).encode("utf-8")

        encrypted_payload = VaultCrypto.encrypt_bytes(
            data=raw_json,
            pin=self._active_pin,
            salt=self.authenticator.salt,
            use_dpapi=self.use_dpapi,
            iterations=self.authenticator.iterations,
        )

        # Atomic file write using a temp file in the same directory
        temp_fd, temp_path = tempfile.mkstemp(
            prefix="vault_",
            suffix=".tmp",
            dir=str(self.vault_dir),
        )
        try:
            with os.fdopen(temp_fd, "wb") as f:
                f.write(encrypted_payload)
            # Replace target atomically
            os.replace(temp_path, self.vault_file)
        except Exception:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            raise

    def _load_encrypted_vault(self, pin: str) -> None:
        """Read and decrypt secrets from disk."""
        if not self.vault_file.exists():
            self._secrets = {}
            return

        assert self.authenticator.salt is not None
        with open(self.vault_file, "rb") as f:
            encrypted_payload = f.read()

        decrypted_bytes = VaultCrypto.decrypt_bytes(
            payload=encrypted_payload,
            pin=pin,
            salt=self.authenticator.salt,
            use_dpapi=self.use_dpapi,
            iterations=self.authenticator.iterations,
        )

        self._secrets = json.loads(decrypted_bytes.decode("utf-8"))

    def _emit(self, event_name: str, data: dict[str, Any]) -> None:
        """Publish an event to the EventBus if configured."""
        if self.events is not None:
            try:
                from core.events.event import NiraEvent
                self.events.publish(NiraEvent(name=event_name, data=data))
            except Exception:
                pass

