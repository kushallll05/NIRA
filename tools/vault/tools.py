"""Secure Vault tools for NIRA."""

from __future__ import annotations

from typing import Any

from security.vault.vault import SecureVault
from tools.base import Tool
from tools.result import ToolResult


class VaultStoreSecretTool(Tool):
    """Store an encrypted secret in Secure Vault."""

    name = "vault.store_secret"
    description = "Store an encrypted credential, API key, or token in Secure Vault. Vault must be unlocked."
    risk_level = "sensitive"

    argument_schema = {
        "key": "str",
        "value": "str",
    }
    optional_arguments = {"category", "metadata"}

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        key = arguments.get("key")
        value = arguments.get("value")
        category = arguments.get("category", "general")
        metadata = arguments.get("metadata")

        if not key or not isinstance(key, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'key' must be a non-empty string.",
            )
        if not isinstance(value, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'value' must be a string.",
            )

        if self.vault.is_locked:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Vault is locked. Unlock vault first before storing secrets.",
            )

        try:
            self.vault.store_secret(
                key=key,
                value=value,
                category=category,
                metadata=metadata,
            )
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Secret '{key}' securely stored in vault under category '{category}'.",
                data={"key": key, "category": category},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to store secret '{key}': {error}",
            )


class VaultGetSecretTool(Tool):
    """Retrieve a decrypted secret from Secure Vault."""

    name = "vault.get_secret"
    description = "Retrieve a decrypted secret from Secure Vault by its key. Vault must be unlocked."
    risk_level = "sensitive"

    argument_schema = {
        "key": "str",
    }
    optional_arguments = set()

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        key = arguments.get("key")
        if not key or not isinstance(key, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'key' must be a non-empty string.",
            )

        if self.vault.is_locked:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Vault is locked. Unlock vault first before accessing secrets.",
            )

        try:
            secret = self.vault.get_secret(key)
            if secret is None:
                return ToolResult(
                    success=False,
                    tool_name=self.name,
                    error=f"Secret '{key}' not found in vault.",
                )

            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Retrieved secret '{key}'.",
                data={"key": key, "value": secret},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to retrieve secret '{key}': {error}",
            )


class VaultListSecretsTool(Tool):
    """List secret metadata in Secure Vault."""

    name = "vault.list_secrets"
    description = "List secret keys and metadata stored in Secure Vault without exposing values. Vault must be unlocked."
    risk_level = "controlled"

    argument_schema = {}
    optional_arguments = set()

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        if self.vault.is_locked:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Vault is locked. Unlock vault first before listing secrets.",
            )

        try:
            secrets_list = self.vault.list_secrets()
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Found {len(secrets_list)} secret(s) in vault.",
                data={"secrets": secrets_list, "count": len(secrets_list)},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to list vault secrets: {error}",
            )


class VaultDeleteSecretTool(Tool):
    """Delete a secret from Secure Vault."""

    name = "vault.delete_secret"
    description = "Delete a secret entry from Secure Vault by key. Vault must be unlocked."
    risk_level = "sensitive"

    argument_schema = {
        "key": "str",
    }
    optional_arguments = set()

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        key = arguments.get("key")
        if not key or not isinstance(key, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'key' must be a non-empty string.",
            )

        if self.vault.is_locked:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Vault is locked. Unlock vault first before deleting secrets.",
            )

        try:
            deleted = self.vault.delete_secret(key)
            if not deleted:
                return ToolResult(
                    success=False,
                    tool_name=self.name,
                    error=f"Secret '{key}' not found in vault.",
                )

            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Deleted secret '{key}' from vault.",
                data={"key": key},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to delete secret '{key}': {error}",
            )


class VaultUnlockTool(Tool):
    """Unlock Secure Vault with master PIN."""

    name = "vault.unlock"
    description = "Unlock the Secure Vault using the master PIN."
    risk_level = "sensitive"

    argument_schema = {
        "pin": "str",
    }
    optional_arguments = set()

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        pin = arguments.get("pin")
        if not pin or not isinstance(pin, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'pin' must be a non-empty string.",
            )

        if not self.vault.is_initialized:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Vault is not initialized. Initialize vault first.",
            )

        if self.vault.authenticator.is_locked_out():
            remaining = self.vault.authenticator.remaining_lockout_seconds()
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Vault is locked out due to failed attempts. Try again in {remaining}s.",
            )

        try:
            success = self.vault.unlock(pin)
            if not success:
                return ToolResult(
                    success=False,
                    tool_name=self.name,
                    error="Invalid master PIN.",
                )

            return ToolResult(
                success=True,
                tool_name=self.name,
                message="Secure Vault unlocked successfully.",
                data={"status": "unlocked"},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to unlock vault: {error}",
            )


class VaultLockTool(Tool):
    """Lock Secure Vault and wipe active session."""

    name = "vault.lock"
    description = "Lock Secure Vault and wipe active session and decrypted keys from memory."
    risk_level = "safe"

    argument_schema = {}
    optional_arguments = set()

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        self.vault.lock()
        return ToolResult(
            success=True,
            tool_name=self.name,
            message="Secure Vault locked.",
            data={"status": "locked"},
            verified=True,
        )


class VaultStatusTool(Tool):
    """Check status of Secure Vault."""

    name = "vault.status"
    description = "Check if Secure Vault is initialized and locked/unlocked."
    risk_level = "safe"

    argument_schema = {}
    optional_arguments = set()

    def __init__(self, vault: SecureVault) -> None:
        self.vault = vault

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        return ToolResult(
            success=True,
            tool_name=self.name,
            message="Vault status retrieved.",
            data={
                "initialized": self.vault.is_initialized,
                "locked": self.vault.is_locked,
                "locked_out": self.vault.authenticator.is_locked_out(),
                "remaining_lockout_seconds": self.vault.authenticator.remaining_lockout_seconds(),
            },
            verified=True,
        )

