"""Tests verifying version single-source-of-truth and test data isolation."""

from pathlib import Path

from cognition.model import LanguageModel
from core.identity.identity import NiraIdentity, read_app_version
from core.nira import NiraCore
from core.state.persistence import StateStore
from learning.demonstration.storage import WorkflowStore
from learning.experience.journal import ExperienceJournal
from memory.store import MemoryStore
from security.authentication.speaker import SpeakerVerifier
from tools.browser.browser import BrowserController
from ui.preferences import UIPreferencesStore
from web.tavily_tracker import TavilyCreditTracker


class _FakeModel(LanguageModel):
    def generate(self, prompt: str, system_prompt: str | None = None) -> str:
        return "ok"


def test_nira_identity_syncs_with_version_file():
    expected = Path("VERSION").read_text(encoding="utf-8").strip()
    assert read_app_version() == expected

    identity = NiraIdentity()
    assert identity.version == expected
    assert expected in identity.describe()

    custom = NiraIdentity(version="9.9.9")
    assert custom.version == "9.9.9"


def test_default_stores_and_core_isolate_into_tmp_path(tmp_path: Path):
    tavily = TavilyCreditTracker()
    exp = ExperienceJournal()
    wf = WorkflowStore()
    state = StateStore()
    mem = MemoryStore()
    prefs = UIPreferencesStore()
    browser = BrowserController()
    speaker = SpeakerVerifier()

    for path in (
        tavily.storage_path,
        exp.storage_path,
        wf.storage_path,
        state.database_path,
        mem.database_path,
        prefs.storage_path,
        browser._storage_state_path,
        speaker.storage_path,
    ):
        resolved = Path(path).resolve()
        assert tmp_path.resolve() in resolved.parents

    core = NiraCore(model=_FakeModel())
    assert tmp_path.resolve() in Path(core.state_store.database_path).resolve().parents
    assert tmp_path.resolve() in Path(core.experience_journal.storage_path).resolve().parents
    assert tmp_path.resolve() in Path(core.workflow_store.storage_path).resolve().parents

