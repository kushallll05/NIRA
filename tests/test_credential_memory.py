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
        assert "test password has been saved" in reply1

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

    def test_password_with_spaces_and_updates(self, tmp_path: Path):
        db_file = tmp_path / "memory.db"

        # 1. Save password with spaces
        engine1 = make_engine(db_file)
        reply1 = engine1.respond("save my gmail password as I love Neha")
        assert "I love Neha" in reply1

        # 2. Query in fresh session
        engine2 = make_engine(db_file)
        reply2 = engine2.respond("whats my gmail password")
        assert reply2 == "Your gmail password is: I love Neha"

        # 3. Update existing password
        reply3 = engine2.respond("update my gmail password to New Secret 999")
        assert "New Secret 999" in reply3

        # 4. Query again in another fresh session
        engine3 = make_engine(db_file)
        reply4 = engine3.respond("whats my gmail password")
        assert reply4 == "Your gmail password is: New Secret 999"

        # 5. Password with trailing filler phrase
        engine3.respond("my insta password is 12345 save it")
        reply5 = engine3.respond("whats my insta password")
        assert reply5 == "Your insta password is: 12345"

    def test_password_typo_and_conversational_correction(self, tmp_path: Path):
        db_file = tmp_path / "memory.db"
        engine = make_engine(db_file)

        # 1. User has a typo 'passord' when setting password
        reply1 = engine.respond("my insta passord is i love neha")
        assert "i love neha" in reply1

        # 2. Query with regular spelling
        reply2 = engine.respond("what is my insta password")
        assert reply2 == "Your insta password is: i love neha"

        # 3. Conversational correction with 'but i said'
        reply3 = engine.respond("but i said my insta password is i love neha 2")
        assert "i love neha 2" in reply3

        # 4. Query with typo 'passord'
        reply4 = engine.respond("whats my insta passord")
        assert reply4 == "Your insta password is: i love neha 2"

