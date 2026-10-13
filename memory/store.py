import json
import sqlite3
from pathlib import Path

from memory.models import Memory


class MemoryStore:
    """
    Persistent SQLite storage for Nira's memories.
    """

    def __init__(
        self,
        database_path: str = "data/nira_memory.db",
    ) -> None:
        self.database_path = Path(database_path)

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._initialize_database()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self.database_path
        )

        connection.row_factory = sqlite3.Row

        return connection

    def _initialize_database(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    memory_id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    memory_type TEXT NOT NULL,
                    importance REAL NOT NULL,
                    created_at TEXT NOT NULL,
                    last_accessed TEXT,
                    metadata TEXT NOT NULL
                )
                """
            )

            connection.commit()

    def save(self, memory: Memory) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO memories (
                    memory_id,
                    content,
                    memory_type,
                    importance,
                    created_at,
                    last_accessed,
                    metadata
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    memory.memory_id,
                    memory.content,
                    memory.memory_type,
                    memory.importance,
                    memory.created_at.isoformat(),
                    (
                        memory.last_accessed.isoformat()
                        if memory.last_accessed
                        else None
                    ),
                    json.dumps(memory.metadata),
                ),
            )

            connection.commit()

    def get(self, memory_id: str) -> Memory | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT *
                FROM memories
                WHERE memory_id = ?
                """,
                (memory_id,),
            ).fetchone()

        if row is None:
            return None

        return self._row_to_memory(row)

    def list_memories(
        self,
        limit: int = 100,
    ) -> list[Memory]:
        """Return stored memories ordered by importance."""
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT *
                FROM memories
                ORDER BY importance DESC, created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()

        return [
            self._row_to_memory(row)
            for row in rows
        ]

    def _row_to_memory(
        self,
        row: sqlite3.Row,
    ) -> Memory:
        from datetime import datetime

        return Memory(
            memory_id=row["memory_id"],
            content=row["content"],
            memory_type=row["memory_type"],
            importance=row["importance"],
            created_at=datetime.fromisoformat(
                row["created_at"]
            ),
            last_accessed=(
                datetime.fromisoformat(
                    row["last_accessed"]
                )
                if row["last_accessed"]
                else None
            ),
            metadata=json.loads(
                row["metadata"]
            ),
        )

    def check_integrity(self) -> bool:
        try:
            with self._connect() as connection:
                rows = connection.execute("PRAGMA integrity_check").fetchall()
                return len(rows) == 1 and rows[0][0] == "ok"
        except Exception:
            return False

    def backup(self, backup_path: str | Path | None = None) -> Path:
        target = Path(backup_path) if backup_path else self.database_path.with_suffix(".mem_bak.db")
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as src:
            with sqlite3.connect(target) as dst:
                src.backup(dst)
        return target

    def restore_backup(self, backup_path: str | Path) -> bool:
        src_path = Path(backup_path)
        if not src_path.is_file():
            return False
        try:
            with sqlite3.connect(src_path) as test_conn:
                rows = test_conn.execute("PRAGMA integrity_check").fetchall()
                if not (len(rows) == 1 and rows[0][0] == "ok"):
                    return False
            with sqlite3.connect(src_path) as src:
                with self._connect() as dst:
                    src.backup(dst)
            return True
        except Exception:
            return False