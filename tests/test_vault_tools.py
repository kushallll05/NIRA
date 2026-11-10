"""Unit tests for Secure Vault tools."""

from pathlib import Path
import pytest

from security.vault.vault import SecureVault
from tools.vault.tools import (
    VaultStoreSecretTool,
    VaultGetSecretTool,
    VaultListSecretsTool,
    VaultDeleteSecretTool,
    VaultUnlockTool,
    VaultLockTool,
    VaultStatusTool,
)


class TestVaultTools:
    def test_vault_tools_lifecycle(self, tmp_path: Path):
        vault = SecureVault(vault_dir=tmp_path)
        status_tool = VaultStatusTool(vault)
        unlock_tool = VaultUnlockTool(vault)
        lock_tool = VaultLockTool(vault)
        store_tool = VaultStoreSecretTool(vault)
        get_tool = VaultGetSecretTool(vault)
        list_tool = VaultListSecretsTool(vault)
        delete_tool = VaultDeleteSecretTool(vault)

        # 1. Status before init
        res = status_tool.execute({})
        assert res.success
        assert not res.data["initialized"]
        assert res.data["locked"]

        # Initialize vault
        vault.initialize("1234")

        # 2. Status after init (unlocked)
        res = status_tool.execute({})
        assert res.data["initialized"]
        assert not res.data["locked"]

        # 3. Store secret
        res = store_tool.execute({"key": "GH_TOKEN", "value": "ghp_123456789", "category": "git"})
        assert res.success
        assert res.data["key"] == "GH_TOKEN"

        # 4. Get secret
        res = get_tool.execute({"key": "GH_TOKEN"})
        assert res.success
        assert res.data["value"] == "ghp_123456789"

        # 5. List secrets
        res = list_tool.execute({})
        assert res.success
        assert res.data["count"] == 1
        assert res.data["secrets"][0]["key"] == "GH_TOKEN"

        # 6. Lock tool
        res = lock_tool.execute({})
        assert res.success
        assert vault.is_locked

        # 7. Access while locked fails
        res = get_tool.execute({"key": "GH_TOKEN"})
        assert not res.success
        assert "Vault is locked" in res.error

        res = store_tool.execute({"key": "KEY2", "value": "val2"})
        assert not res.success
        assert "Vault is locked" in res.error

        # 8. Unlock with wrong PIN fails
        res = unlock_tool.execute({"pin": "0000"})
        assert not res.success
        assert "Invalid master PIN" in res.error

        # 9. Unlock with right PIN succeeds
        res = unlock_tool.execute({"pin": "1234"})
        assert res.success

        # 10. Delete secret
        res = delete_tool.execute({"key": "GH_TOKEN"})
        assert res.success
        assert not vault.has_secret("GH_TOKEN")

