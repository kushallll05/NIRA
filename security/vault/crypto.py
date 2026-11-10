"""Cryptographic utilities for NIRA Secure Vault.

Combines PIN-derived Encrypt-then-MAC stream cipher (PBKDF2-HMAC-SHA256)
with Windows Data Protection API (DPAPI) for multi-tier hardware/OS-backed encryption.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from typing import Tuple

try:
    import win32crypt
    HAS_DPAPI = True
except ImportError:
    HAS_DPAPI = False


class VaultCrypto:
    """Handles key derivation, layered encryption, and MAC verification."""

    DEFAULT_ITERATIONS = 100_000
    KEY_LEN = 32
    NONCE_LEN = 16
    MAC_LEN = 32

    @classmethod
    def derive_keys(
        cls,
        pin: str,
        salt: bytes,
        iterations: int = DEFAULT_ITERATIONS,
    ) -> Tuple[bytes, bytes]:
        """Derive two 256-bit keys (encryption key and MAC key) from PIN and salt."""
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            pin.encode("utf-8"),
            salt,
            iterations,
            dklen=cls.KEY_LEN * 2,
        )
        return derived[:cls.KEY_LEN], derived[cls.KEY_LEN:]

    @classmethod
    def _generate_keystream(cls, key: bytes, nonce: bytes, length: int) -> bytes:
        """Generate a cryptographically secure keystream using HMAC-SHA256 counter mode."""
        stream = bytearray()
        counter = 0
        while len(stream) < length:
            chunk = hmac.new(
                key,
                nonce + counter.to_bytes(4, "big"),
                hashlib.sha256,
            ).digest()
            stream.extend(chunk)
            counter += 1
        return bytes(stream[:length])

    @classmethod
    def encrypt_bytes(
        cls,
        data: bytes,
        pin: str,
        salt: bytes,
        use_dpapi: bool = True,
        iterations: int = DEFAULT_ITERATIONS,
    ) -> bytes:
        """Encrypt plaintext bytes with PIN-derived cipher and optional Windows DPAPI.

        Format:
        [1-byte flags (0x01: DPAPI used, 0x00: standard)]
        [16-byte nonce]
        [32-byte HMAC-SHA256 authentication tag]
        [N-byte ciphertext]
        """
        key_enc, key_mac = cls.derive_keys(pin, salt, iterations)
        nonce = secrets.token_bytes(cls.NONCE_LEN)
        keystream = cls._generate_keystream(key_enc, nonce, len(data))
        ciphertext = bytes(a ^ b for a, b in zip(data, keystream))

        mac = hmac.new(key_mac, nonce + ciphertext, hashlib.sha256).digest()
        payload = nonce + mac + ciphertext

        if use_dpapi and HAS_DPAPI:
            try:
                protected = win32crypt.CryptProtectData(
                    payload,
                    "Nira Vault Secret",
                    None,
                    None,
                    None,
                    0,
                )
                return b"\x01" + protected
            except Exception:
                # If DPAPI fails for any OS reason, fallback to non-DPAPI payload with 0x00 prefix
                pass

        return b"\x00" + payload

    @classmethod
    def decrypt_bytes(
        cls,
        payload: bytes,
        pin: str,
        salt: bytes,
        use_dpapi: bool = True,
        iterations: int = DEFAULT_ITERATIONS,
    ) -> bytes:
        """Decrypt ciphertext and verify MAC authentication tag."""
        if not payload or len(payload) < 1 + cls.NONCE_LEN + cls.MAC_LEN:
            raise ValueError("Encrypted payload is corrupted or truncated.")

        flag = payload[0]
        data = payload[1:]

        if flag == 0x01:
            if not HAS_DPAPI:
                raise RuntimeError("DPAPI payload encountered but win32crypt is not available.")
            try:
                data = win32crypt.CryptUnprotectData(data, None, None, None, 0)[1]
            except Exception as e:
                raise ValueError(f"OS decryption failed: {e}") from e

        if len(data) < cls.NONCE_LEN + cls.MAC_LEN:
            raise ValueError("Decrypted inner payload is invalid.")

        nonce = data[:cls.NONCE_LEN]
        mac = data[cls.NONCE_LEN:cls.NONCE_LEN + cls.MAC_LEN]
        ciphertext = data[cls.NONCE_LEN + cls.MAC_LEN:]

        key_enc, key_mac = cls.derive_keys(pin, salt, iterations)
        expected_mac = hmac.new(key_mac, nonce + ciphertext, hashlib.sha256).digest()

        if not hmac.compare_digest(mac, expected_mac):
            raise ValueError("Authentication failed: invalid PIN or corrupted vault data.")

        keystream = cls._generate_keystream(key_enc, nonce, len(ciphertext))
        return bytes(a ^ b for a, b in zip(ciphertext, keystream))

