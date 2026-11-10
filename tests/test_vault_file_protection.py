"""Unit tests ensuring Secure Vault storage is protected from standard file tools."""

from pathlib import Path
import pytest

from tools.files.controller import FileController


class TestVaultFileProtection:
    def test_file_tools_cannot_read_vault(self, tmp_path: Path):
        controller = FileController(base_directory=str(tmp_path))
        vault_dir = tmp_path / "data" / "vault"
        vault_dir.mkdir(parents=True, exist_ok=True)
        secret_file = vault_dir / "vault.enc"
        secret_file.write_text("encrypted_binary_payload")

        # read_text
        res = controller.read_text("data/vault/vault.enc")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

        # read_document
        res = controller.read_document("data/vault/vault.enc")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

    def test_file_tools_cannot_modify_vault(self, tmp_path: Path):
        controller = FileController(base_directory=str(tmp_path))
        vault_dir = tmp_path / "data" / "vault"
        vault_dir.mkdir(parents=True, exist_ok=True)

        # write_text
        res = controller.write_text("data/vault/fake.txt", "injected_data")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

        # append_text
        res = controller.append_text("data/vault/fake.txt", "injected_data")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

        # delete_file
        res = controller.delete_file("data/vault/vault.enc")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

    def test_file_tools_cannot_inspect_vault_dir(self, tmp_path: Path):
        controller = FileController(base_directory=str(tmp_path))
        vault_dir = tmp_path / "data" / "vault"
        vault_dir.mkdir(parents=True, exist_ok=True)
        (vault_dir / "vault.enc").write_text("enc")

        # list_directory
        res = controller.list_directory("data/vault")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

        # file_info
        res = controller.file_info("data/vault/vault.enc")
        assert not res.success
        assert "Secure Vault storage is protected" in res.error

