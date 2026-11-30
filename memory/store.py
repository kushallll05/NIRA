
import json
import sqlite3
from pathlib import Path
from datetime import datetime, timezone

from memory.models import Memory


class MemoryStore:
    """Persistent SQLite storage for Nira's memories."""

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
            self.database_path,
            timeout=10,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_database(self) -> None:
        try:
            self._create_schema()
        except sqlite3.DatabaseError:
            self._quarantine_corrupted_database()
            self._create_schema()

    def _create_schema(self) -> None:
        connection = self._connect()
        try:
            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS memories (
                        memory_id TEXT PRIMARY KEY,
                        content TEXT NOT NULL,
                        memory_type TEXT NOT NULL,
                        importance REAL NOT NULL,
                        created_at TEXT NOT NULL,
                        last_accessed TEXT,
                        metadata TEXT NOT NULL
                    )
                """)
                connection.execute("""
                    CREATE INDEX IF NOT EXISTS
                    idx_memories_importance_created
                    ON memories (importance DESC, created_at DESC)
                """)
        finally:
            connection.close()

    def _quarantine_corrupted_database(self) -> None:
        """Preserve a corrupted SQLite file with a timestamp suffix before recreating."""
        if not self.database_path.exists():
            return
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        backup_path = self.database_path.with_name(f"{self.database_path.name}.corrupt.{stamp}")
        self.database_path.replace(backup_path)
        for suffix in ("-wal", "-shm"):
            sidecar = self.database_path.with_name(f"{self.database_path.name}{suffix}")
            if sidecar.exists():
                sidecar.unlink(missing_ok=True)

    def save(self, memory: Memory) -> None:
        content = memory.content.strip()
        if not content:
            raise ValueError("Memory content cannot be empty.")

        if not 0.0 <= float(memory.importance) <= 1.0:
            raise ValueError("Memory importance must be between 0 and 1.")

        metadata = json.dumps(memory.metadata)

        with self._connect() as connection:
            connection.execute("""
                INSERT OR REPLACE INTO memories (
                    memory_id, content, memory_type, importance,
                    created_at, last_accessed, metadata
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                memory.memory_id,
                content,
                memory.memory_type,
                float(memory.importance),
                memory.created_at.isoformat(),
                (
                    memory.last_accessed.isoformat()
                    if memory.last_accessed else None
                ),
                metadata,
            ))

    def get(self, memory_id: str) -> Memory | None:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT *
                FROM memories
                WHERE memory_id = ?
            """, (memory_id,)).fetchone()

        return self._row_to_memory(row) if row else None

    def list_memories(self, limit: int = 100) -> list[Memory]:
        if limit <= 0:
            return []

        limit = min(limit, 10_000)

        with self._connect() as connection:
            rows = connection.execute("""
                SELECT *
                FROM memories
                ORDER BY importance DESC, created_at DESC
                LIMIT ?
            """, (limit,)).fetchall()

        return [self._row_to_memory(row) for row in rows]

    def mark_accessed(self, memory_id: str) -> bool:
        """Update the last-accessed timestamp for an existing memory."""
        timestamp = datetime.now(timezone.utc).isoformat()

        with self._connect() as connection:
            cursor = connection.execute("""
                UPDATE memories
                SET last_accessed = ?
                WHERE memory_id = ?
            """, (timestamp, memory_id))

        return cursor.rowcount > 0

    def _row_to_memory(self, row: sqlite3.Row) -> Memory:
        metadata = json.loads(row["metadata"])

        if not isinstance(metadata, dict):
            metadata = {}

        return Memory(
            memory_id=row["memory_id"],
            content=row["content"],
            memory_type=row["memory_type"],
            importance=row["importance"],
            created_at=datetime.fromisoformat(row["created_at"]),
            last_accessed=(
                datetime.fromisoformat(row["last_accessed"])
                if row["last_accessed"] else None
            ),
            metadata=metadata,
        )

    def check_integrity(self) -> bool:
        try:
            with self._connect() as connection:
                rows = connection.execute(
                    "PRAGMA integrity_check"
                ).fetchall()
                return len(rows) == 1 and rows[0][0] == "ok"
        except (sqlite3.Error, OSError):
            return False

    def backup(
        self,
        backup_path: str | Path | None = None,
    ) -> Path:
        target = (
            Path(backup_path)
            if backup_path
            else self.database_path.with_suffix(".mem_bak.db")
        )

        if target.resolve() == self.database_path.resolve():
            raise ValueError("Backup path must differ from the database path.")

        target.parent.mkdir(parents=True, exist_ok=True)

        with self._connect() as source:
            with sqlite3.connect(target) as destination:
                source.backup(destination)

        return target

    def restore_backup(self, backup_path: str | Path) -> bool:
        source_path = Path(backup_path)

        if not source_path.is_file():
            return False

        if source_path.resolve() == self.database_path.resolve():
            return False

        try:
            with sqlite3.connect(source_path) as source:
                result = source.execute(
                    "PRAGMA integrity_check"
                ).fetchall()

                if len(result) != 1 or result[0][0] != "ok":
                    return False

                # Verify the backup has the expected memories table.
                source.execute("SELECT * FROM memories LIMIT 0")

                with self._connect() as destination:
                    source.backup(destination)

            return True
        except (sqlite3.Error, OSError):
            return False
