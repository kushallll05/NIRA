"""Unit tests verifying password saving and retrieval across sessions."""

from pathlib import Path
import pytest

from cognition.engine import CognitiveEngine
from conversation.manager import ConversationManager
from memory.formation import MemoryFormation
from memory.manager import MemoryManager
from memory.store import MemoryStore
from security.vault.vault import SecureVault


class DummyModel:
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "I am a helpful assistant."


def make_engine(db_path: Path, vault_dir: Path | None = None) -> CognitiveEngine:
    store = MemoryStore(database_path=str(db_path))
    memory = MemoryManager(store=store)
    formation = MemoryFormation(memory=memory)
    vault = SecureVault(vault_dir=vault_dir) if vault_dir else None
    return CognitiveEngine(
        model=DummyModel(),
        conversation=ConversationManager(),
        memory=memory,
        memory_formation=formation,
        vault=vault,
    )


class TestCredentialMemoryAcrossSessions:
    def test_save_and_retrieve_password_in_new_session(self, tmp_path: Path):
        db_file = tmp_path / "memory.db"

        # Session 1: User saves a password
        engine1 = make_engine(db_file)
        reply1 = engine1.respond("save test password as 1234")
        assert "Saved your test password" in reply1

        # Session 2: Fresh engine (simulating app restart)
        engine2 = make_engine(db_file)
        # Empty conversation in new session
        assert len(engine2.conversation.active_session.messages) == 0

        # User asks for test password in new session
        reply2 = engine2.respond("whats test password")
        assert "Your test password is: 1234" in reply2

        # Other query variations
        assert "1234" in engine2.respond("what is test password")
        assert "1234" in engine2.respond("what is my test password")
        assert "1234" in engine2.respond("show test password")

    def test_unknown_password_response(self, tmp_path: Path):
        db_file = tmp_path / "memory.db"
        engine = make_engine(db_file)

        reply = engine.respond("whats test password")
        assert "I don't have a saved test password" in reply

    def test_vault_backed_password_retrieval(self, tmp_path: Path):
        db_file = tmp_path / "memory.db"
        vault_dir = tmp_path / "vault"

        # Initialize vault
        vault = SecureVault(vault_dir=vault_dir)
        vault.initialize("9999")
        vault.store_secret("wifi_password", "wificode555", category="password")

        engine = make_engine(db_file, vault_dir=vault_dir)
        # Vault is currently unlocked in this engine
        engine.vault.unlock("9999")

        reply = engine.respond("what is wifi password")
        assert "Your wifi password is: wificode555" in reply

        # When locked
        engine.vault.lock()
        reply_locked = engine.respond("what is wifi password")
        assert "Secure Vault" in reply_locked
        assert "unlock" in reply_locked.lower()

