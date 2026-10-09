
import json
import sqlite3
from pathlib import Path
from typing import Any


class StateStore:
    """Persists Nira's runtime state in SQLite."""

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
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_database(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS nira_state (
                    state_id INTEGER PRIMARY KEY CHECK (state_id = 1),
                    snapshot TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def save(self, snapshot: dict[str, Any]) -> None:
        if not isinstance(snapshot, dict):
            raise TypeError("State snapshot must be a dictionary.")

        payload = json.dumps(snapshot)

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO nira_state (state_id, snapshot, updated_at)
                VALUES (1, ?, datetime('now'))
                ON CONFLICT(state_id) DO UPDATE SET
                    snapshot = excluded.snapshot,
                    updated_at = excluded.updated_at
                """,
                (payload,),
            )


    def load(self) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT snapshot FROM nira_state WHERE state_id = 1"
            ).fetchone()

        if row is None:
            return None

        try:
            snapshot = json.loads(row["snapshot"])
        except json.JSONDecodeError as exc:
            raise ValueError(
                "Stored Nira state contains invalid JSON."
            ) from exc

        if not isinstance(snapshot, dict):
            raise ValueError(
                "Stored Nira state is not a dictionary."
            )

        return snapshot

