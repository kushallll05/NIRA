import base64
import hashlib
import hmac
import math
import secrets
import socket
from collections import Counter
from typing import Dict, List, Union


class CryptoSecurityToolkit:
    def generate_hash(self, data: str, algorithm: str = "sha256") -> str:
        algo = algorithm.lower()
        if algo not in hashlib.algorithms_available:
            raise ValueError(f"Unsupported hash algorithm: {algorithm}")
        hasher = hashlib.new(algo)
        hasher.update(data.encode("utf-8"))
        return hasher.hexdigest()

    def verify_hmac(self, message: str, key: str, signature: str, algorithm: str = "sha256") -> bool:
        expected = hmac.new(
            key.encode("utf-8"),
            message.encode("utf-8"),
            getattr(hashlib, algorithm.lower())
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def encode_data(self, data: str, encoding: str = "base64") -> str:
        raw = data.encode("utf-8")
        if encoding == "base64":
            return base64.b64encode(raw).decode("utf-8")
        if encoding == "hex":
            return raw.hex()
        raise ValueError(f"Unsupported encoding: {encoding}")

    def decode_data(self, payload: str, encoding: str = "base64") -> str:
        if encoding == "base64":
            return base64.b64decode(payload.encode("utf-8")).decode("utf-8", errors="replace")
        if encoding == "hex":
            return bytes.fromhex(payload).decode("utf-8", errors="replace")
        raise ValueError(f"Unsupported encoding: {encoding}")

    def xor_cipher(self, data: Union[str, bytes], key: Union[str, bytes]) -> str:
        data_bytes = data.encode("utf-8") if isinstance(data, str) else data
        key_bytes = key.encode("utf-8") if isinstance(key, str) else key
        output = bytearray(len(data_bytes))
        for i in range(len(data_bytes)):
            output[i] = data_bytes[i] ^ key_bytes[i % len(key_bytes)]
        return output.hex()

    def calculate_entropy(self, data: Union[str, bytes]) -> float:
        raw = data.encode("utf-8") if isinstance(data, str) else data
        if not raw:
            return 0.0
        counts = Counter(raw)
        length = len(raw)
        return -sum((count / length) * math.log2(count / length) for count in counts.values())

    def scan_ports(self, host: str, ports: List[int], timeout: float = 0.5) -> Dict[int, str]:
        results = {}
        for port in ports:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.settimeout(timeout)
                status = sock.connect_ex((host, port))
                results[port] = "OPEN" if status == 0 else "CLOSED"
        return results

    def generate_secure_token(self, byte_length: int = 32) -> str:
        return secrets.token_hex(byte_length)