"""Regression tests added during NIRA full-system QA audit."""

from __future__ import annotations

from unittest.mock import MagicMock

from memory.models import Memory
from memory.store import MemoryStore
from tools.browser.browser import BrowserCloseTabTool, BrowserController
from tools.files.controller import FileController


def test_browser_close_tab_default_index_closes_active_tab(monkeypatch):
    """BrowserCloseTabTool without an explicit index must close the active tab instead of failing on -1."""
    ctrl = BrowserController()
    p0 = MagicMock()
    p0.url = "https://example.com/1"
    p0.title.return_value = "One"
    p1 = MagicMock()
    p1.url = "https://example.com/2"
    p1.title.return_value = "Two"

    pages = [p0, p1]
    ctx = MagicMock()
    type(ctx).pages = property(lambda self: list(pages))

    def close_p1():
        pages.remove(p1)

    p1.close.side_effect = close_p1

    ctrl._context = ctx
    ctrl._page = p1
    monkeypatch.setattr(ctrl, "_ensure_active_page", lambda: None)
    monkeypatch.setattr(ctrl, "_is_active_page", lambda p: p in pages)

    tool = BrowserCloseTabTool(ctrl)
    assert "index" in tool.optional_arguments

    res = tool.execute({})
    assert res.success is True
    assert res.data["remaining_tabs"] == 1
    assert ctrl._page is p0

    bad = tool.execute({"index": -2})
    assert bad.success is False
    assert "Invalid tab index: -2" in (bad.error or "")


def test_file_controller_blocks_secret_env_and_protected_dirs(tmp_path):
    """FileController.read_text must block .env secret files and Windows protected directories."""
    (tmp_path / ".env").write_text("OPENAI_API_KEY=sk-secret-test\n", encoding="utf-8")
    (tmp_path / ".env.example").write_text("OPENAI_API_KEY=\n", encoding="utf-8")

    fc = FileController(base_directory=str(tmp_path))

    blocked_env = fc.read_text(".env")
    assert blocked_env.success is False
    assert "Access denied" in (blocked_env.error or "")

    allowed_example = fc.read_text(".env.example")
    assert allowed_example.success is True

    blocked_sys = fc.read_text(r"C:\Windows\System32\drivers\etc\hosts")
    assert blocked_sys.success is False
    assert "Access denied" in (blocked_sys.error or "")


def test_memory_store_recovers_from_corrupted_sqlite_db(tmp_path):
    """MemoryStore must quarantine a corrupted SQLite DB and recreate a usable database."""
    db_path = tmp_path / "nira_memory.db"
    db_path.write_bytes(b"corrupted non-sqlite header bytes 1234567890")

    store = MemoryStore(database_path=str(db_path))
    corrupt_backups = list(tmp_path.glob("nira_memory.db.corrupt.*"))
    assert len(corrupt_backups) == 1

    store.save(Memory(content="Recovered cleanly", memory_type="fact", importance=0.9))
    recalled = store.list_memories(limit=5)
    assert len(recalled) == 1
    assert recalled[0].content == "Recovered cleanly"
