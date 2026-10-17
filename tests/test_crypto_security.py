from tools.crypto_security import CryptoSecurityToolkit


def test_crypto_toolkit_initialization():
    toolkit = CryptoSecurityToolkit()
    assert toolkit is not None


def test_hash_generation():
    toolkit = CryptoSecurityToolkit()
    h = toolkit.generate_hash(data="nira", algorithm="sha256")
    assert isinstance(h, str)
    assert len(h) == 64


def test_base64_codec():
    toolkit = CryptoSecurityToolkit()
    original = "JARVIS_AGNET_2026"
    encoded = toolkit.encode_data(data=original, encoding="base64")
    decoded = toolkit.decode_data(payload=encoded, encoding="base64")
    assert decoded == original


def test_entropy_calculation():
    toolkit = CryptoSecurityToolkit()
    entropy = toolkit.calculate_entropy(data="ABCDEF123456")
    assert isinstance(entropy, float)
    assert entropy > 0.0