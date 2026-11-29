"""Shared pytest fixtures keeping test-time persistence isolated from tracked data/."""

from __future__ import annotations

import functools
import inspect
from pathlib import Path
import pytest

from core.state.persistence import StateStore
from evolution.sandbox.workspace import SandboxWorkspace
from evolution.versions.registry import VersionRegistry
from guardian.updater import UpdateManager
from learning.demonstration.storage import WorkflowStore
from learning.experience.journal import ExperienceJournal
from learning.web.knowledge_base import KnowledgeBase
from memory.semantic import SemanticMemoryStore
from memory.store import MemoryStore
from perception.camera import CameraPerception
from perception.screen import ScreenPerception
from security.authentication.speaker import SpeakerVerifier
from security.vault.vault import SecureVault
from tools.browser.browser import BrowserController
import ui.preferences as ui_preferences
import web.tavily_tracker as tavily_tracker


def _patch_default_path_init(
    monkeypatch: pytest.MonkeyPatch,
    cls: type,
    param_name: str,
    default_sentinel: str | None,
    isolated_path: Path,
) -> None:
    """Wrap ``cls.__init__`` so omitted/default storage paths redirect to ``isolated_path``."""
    orig_init = cls.__init__
    sig = inspect.signature(orig_init)

    @functools.wraps(orig_init)
    def wrapped_init(self, *args, **kwargs):
        bound = sig.bind_partial(self, *args, **kwargs)
        current = bound.arguments.get(param_name)
        is_default = (
            param_name not in bound.arguments
            or (default_sentinel is None and current is None)
            or (default_sentinel is not None and str(current) == default_sentinel)
        )
        if is_default:
            kwargs[param_name] = str(isolated_path)
            if param_name in bound.arguments and param_name not in kwargs:
                # Replace positional default if explicitly passed matching sentinel
                params = list(sig.parameters.keys())
                pos_idx = params.index(param_name) - 1  # exclude 'self'
                if 0 <= pos_idx < len(args):
                    args_list = list(args)
                    args_list[pos_idx] = str(isolated_path)
                    args = tuple(args_list)
                    kwargs.pop(param_name, None)
        return orig_init(self, *args, **kwargs)

    monkeypatch.setattr(cls, "__init__", wrapped_init)


@pytest.fixture(autouse=True)
def _isolate_default_data_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    """Route default ``data/`` persistence paths into ``tmp_path`` for every test."""
    test_data = tmp_path / "_nira_test_data"
    test_data.mkdir(parents=True, exist_ok=True)

    # Dynamic module/class defaults evaluated at instantiation time
    monkeypatch.setattr(tavily_tracker, "DEFAULT_STORAGE_PATH", test_data / "tavily_credits.json")
    monkeypatch.setattr(ui_preferences, "DEFAULT_PREFERENCES_PATH", test_data / "ui_preferences.json")
    monkeypatch.setattr(KnowledgeBase, "DEFAULT_DB_PATH", str(test_data / "knowledge.db"))
    monkeypatch.setattr(SemanticMemoryStore, "DEFAULT_DB_PATH", str(test_data / "semantic_memory.db"))
    monkeypatch.setattr(SecureVault, "DEFAULT_VAULT_DIR", str(test_data / "vault"))
    monkeypatch.setattr(SpeakerVerifier, "DEFAULT_STORAGE_PATH", test_data / "voice_profile.json")

    # Default parameter literals evaluated at class definition time
    _patch_default_path_init(
        monkeypatch, StateStore, "database_path", "data/nira_memory.db", test_data / "nira_state.db"
    )
    _patch_default_path_init(
        monkeypatch, MemoryStore, "database_path", "data/nira_memory.db", test_data / "nira_memory.db"
    )
    _patch_default_path_init(
        monkeypatch,
        ExperienceJournal,
        "storage_path",
        "data/experience_journal.json",
        test_data / "experience_journal.json",
    )
    _patch_default_path_init(
        monkeypatch,
        WorkflowStore,
        "storage_path",
        "data/workflows.json",
        test_data / "workflows.json",
    )
    _patch_default_path_init(
        monkeypatch,
        VersionRegistry,
        "registry_path",
        "data/evolution_versions.json",
        test_data / "evolution_versions.json",
    )
    _patch_default_path_init(
        monkeypatch,
        SandboxWorkspace,
        "sandbox_root",
        "data/evolution_sandbox",
        test_data / "evolution_sandbox",
    )
    _patch_default_path_init(
        monkeypatch,
        UpdateManager,
        "backup_root",
        "data/backups/updates",
        test_data / "backups" / "updates",
    )
    _patch_default_path_init(
        monkeypatch,
        ScreenPerception,
        "save_dir",
        "data/perception/screens",
        test_data / "perception" / "screens",
    )
    _patch_default_path_init(
        monkeypatch,
        CameraPerception,
        "save_dir",
        "data/perception/camera",
        test_data / "perception" / "camera",
    )

    # BrowserController sets _storage_state_path = Path("data") / "browser_state.json" when user_data_dir is None
    orig_browser_init = BrowserController.__init__

    @functools.wraps(orig_browser_init)
    def wrapped_browser_init(self, user_data_dir=None):
        orig_browser_init(self, user_data_dir=user_data_dir)
        if user_data_dir is None:
            self._storage_state_path = test_data / "browser_state.json"

    monkeypatch.setattr(BrowserController, "__init__", wrapped_browser_init)

