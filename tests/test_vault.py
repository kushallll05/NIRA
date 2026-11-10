"""Unit tests for Secure Vault and cryptographic primitives."""

from pathlib import Path
import pytest

from security.vault.crypto import VaultCrypto
from security.vault.vault import SecureVault


class TestVaultCrypto:
    def test_encrypt_decrypt_roundtrip(self):
        salt = b"0" * 32
        data = b"my secret API token 987654321"
        pin = "1234"

        # Encrypt with DPAPI if available
        enc = VaultCrypto.encrypt_bytes(data, pin, salt, use_dpapi=True, iterations=10_000)
        dec = VaultCrypto.decrypt_bytes(enc, pin, salt, use_dpapi=True, iterations=10_000)
        assert dec == data

        # Encrypt without DPAPI fallback
        enc_no_dpapi = VaultCrypto.encrypt_bytes(data, pin, salt, use_dpapi=False, iterations=10_000)
        assert enc_no_dpapi[0] == 0x00
        dec_no_dpapi = VaultCrypto.decrypt_bytes(enc_no_dpapi, pin, salt, use_dpapi=False, iterations=10_000)
        assert dec_no_dpapi == data

    def test_wrong_pin_fails_authentication(self):
        salt = b"1" * 32
        data = b"top secret data"
        enc = VaultCrypto.encrypt_bytes(data, "1111", salt, use_dpapi=False, iterations=10_000)

        with pytest.raises(ValueError, match="Authentication failed"):
            VaultCrypto.decrypt_bytes(enc, "2222", salt, use_dpapi=False, iterations=10_000)

    def test_corrupted_payload_fails(self):
        salt = b"1" * 32
        data = b"top secret data"
        enc = VaultCrypto.encrypt_bytes(data, "1111", salt, use_dpapi=False, iterations=10_000)

        # Corrupt one byte of ciphertext
        corrupted = bytearray(enc)
        corrupted[-1] ^= 0xFF
        with pytest.raises(ValueError):
            VaultCrypto.decrypt_bytes(bytes(corrupted), "1111", salt, use_dpapi=False, iterations=10_000)


class TestSecureVault:
    def test_initialization_and_locking(self, tmp_path: Path):
        vault = SecureVault(vault_dir=tmp_path)
        assert not vault.is_initialized
        assert vault.is_locked

        vault.initialize("9876")
        assert vault.is_initialized
        assert not vault.is_locked  # Initialized vault is unlocked

        # Cannot re-initialize
        with pytest.raises(RuntimeError):
            vault.initialize("0000")

        # Explicit lock
        vault.lock()
        assert vault.is_locked

        # Unlock with wrong pin
        assert not vault.unlock("0000")
        assert vault.is_locked

        # Unlock with right pin
        assert vault.unlock("9876")
        assert not vault.is_locked

    def test_secrets_crud(self, tmp_path: Path):
        vault = SecureVault(vault_dir=tmp_path)
        vault.initialize("1234")

        # Store secrets
        vault.store_secret("ANTHROPIC_KEY", "sk-ant-test-123", category="api_key")
        vault.store_secret("DB_PASSWORD", "super_secret_pw", category="database")

        assert vault.has_secret("ANTHROPIC_KEY")
        assert vault.has_secret("DB_PASSWORD")
        assert not vault.has_secret("NON_EXISTENT")

        # Retrieve secrets
        assert vault.get_secret("ANTHROPIC_KEY") == "sk-ant-test-123"
        assert vault.get_secret("DB_PASSWORD") == "super_secret_pw"
        assert vault.get_secret("NON_EXISTENT") is None

        # List secrets (metadata only, values hidden)
        secrets_list = vault.list_secrets()
        assert len(secrets_list) == 2
        keys = [s["key"] for s in secrets_list]
        assert "ANTHROPIC_KEY" in keys
        assert "DB_PASSWORD" in keys
        for s in secrets_list:
            assert "value" not in s

        # Delete secret
        assert vault.delete_secret("DB_PASSWORD")
        assert not vault.has_secret("DB_PASSWORD")
        assert not vault.delete_secret("DB_PASSWORD")  # Already deleted

    def test_locked_vault_blocks_access(self, tmp_path: Path):
        vault = SecureVault(vault_dir=tmp_path)
        vault.initialize("1234")
        vault.store_secret("MY_KEY", "value123")
        vault.lock()

        with pytest.raises(PermissionError):
            vault.get_secret("MY_KEY")
        with pytest.raises(PermissionError):
            vault.store_secret("KEY2", "value456")
        with pytest.raises(PermissionError):
            vault.list_secrets()
        with pytest.raises(PermissionError):
            vault.delete_secret("MY_KEY")

    def test_persistence_across_instances(self, tmp_path: Path):
        v1 = SecureVault(vault_dir=tmp_path)
        v1.initialize("4321")
        v1.store_secret("SERVICE_TOKEN", "tok_live_xyz", category="tokens")
        v1.lock()

        # Create new vault instance from same disk directory
        v2 = SecureVault(vault_dir=tmp_path)
        assert v2.is_initialized
        assert v2.is_locked
        assert v2.unlock("4321")
        assert v2.get_secret("SERVICE_TOKEN") == "tok_live_xyz"

    def test_change_pin_re_encrypts(self, tmp_path: Path):
        vault = SecureVault(vault_dir=tmp_path)
        vault.initialize("1111")
        vault.store_secret("API_KEY", "key_abc")

        # Change PIN from 1111 to 2222
        assert vault.change_pin("1111", "2222")

        # Old PIN no longer works
        vault.lock()
        assert not vault.unlock("1111")
        # New PIN works and recovers secret
        assert vault.unlock("2222")
        assert vault.get_secret("API_KEY") == "key_abc"

