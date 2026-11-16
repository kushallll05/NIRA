"""Knowledge Base storage for NIRA Web Learning.

Persists verified facts, sources, confidence scores, and time-sensitive
freshness metadata into SQLite.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any
from uuid import uuid4

from learning.web.verifier import VerifiedFact


class KnowledgeBase:
    """Manages persistent SQLite storage of verified learned facts."""

    DEFAULT_DB_PATH = "data/knowledge/knowledge.db"

    def __init__(self, database_path: str | Path | None = None) -> None:
        self.db_path = Path(database_path or self.DEFAULT_DB_PATH).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS facts (
                    fact_id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    sources TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    is_time_sensitive INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    uncertainty_notes TEXT,
                    access_count INTEGER DEFAULT 0
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_facts_topic
                ON facts(topic COLLATE NOCASE)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_facts_expires
                ON facts(expires_at)
            """)

    def store_fact(self, fact: VerifiedFact) -> str:
        """Store or update a verified fact in the knowledge base."""
        fact_id = str(uuid4())
        now = datetime.now(timezone.utc)
        expires_at = (now + timedelta(days=fact.ttl_days)).isoformat()

        with self._connect() as conn:
            # Check if an existing fact exists for this topic and replace it
            existing = conn.execute(
                "SELECT fact_id FROM facts WHERE lower(topic) = lower(?)",
                (fact.topic,),
            ).fetchone()

            if existing:
                fact_id = existing["fact_id"]
                conn.execute("""
                    UPDATE facts SET
                        summary = ?,
                        sources = ?,
                        confidence = ?,
                        is_time_sensitive = ?,
                        created_at = ?,
                        expires_at = ?,
                        uncertainty_notes = ?,
                        access_count = access_count + 1
                    WHERE fact_id = ?
                """, (
                    fact.summary,
                    json.dumps(fact.sources),
                    float(fact.confidence),
                    1 if fact.is_time_sensitive else 0,
                    fact.verified_at,
                    expires_at,
                    fact.uncertainty_notes,
                    fact_id,
                ))
            else:
                conn.execute("""
                    INSERT INTO facts (
                        fact_id, topic, summary, sources, confidence,
                        is_time_sensitive, created_at, expires_at,
                        uncertainty_notes, access_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """, (
                    fact_id,
                    fact.topic,
                    fact.summary,
                    json.dumps(fact.sources),
                    float(fact.confidence),
                    1 if fact.is_time_sensitive else 0,
                    fact.verified_at,
                    expires_at,
                    fact.uncertainty_notes,
                ))

        return fact_id

    def query(
        self,
        topic: str,
        include_expired: bool = False,
    ) -> list[VerifiedFact]:
        """Query knowledge base for facts matching topic keywords."""
        if not topic or not topic.strip():
            return []

        clean_topic = topic.strip().lower()
        now_iso = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            query_sql = """
                SELECT * FROM facts
                WHERE (lower(topic) LIKE ? OR lower(summary) LIKE ?)
            """
            params: list[Any] = [f"%{clean_topic}%", f"%{clean_topic}%"]

            if not include_expired:
                query_sql += " AND expires_at >= ?"
                params.append(now_iso)

            query_sql += " ORDER BY confidence DESC, created_at DESC"

            rows = conn.execute(query_sql, params).fetchall()

            # Increment access counts
            if rows:
                ids = [r["fact_id"] for r in rows]
                placeholders = ",".join("?" for _ in ids)
                conn.execute(
                    f"UPDATE facts SET access_count = access_count + 1 WHERE fact_id IN ({placeholders})",
                    ids,
                )

        facts: list[VerifiedFact] = []
        for r in rows:
            sources = json.loads(r["sources"]) if r["sources"] else []
            facts.append(VerifiedFact(
                topic=r["topic"],
                summary=r["summary"],
                confidence=r["confidence"],
                sources=sources,
                is_time_sensitive=bool(r["is_time_sensitive"]),
                ttl_days=30,
                consensus=True,
                uncertainty_notes=r["uncertainty_notes"] or "",
                verified_at=r["created_at"],
            ))
        return facts

    def needs_recheck(self, topic_or_id: str) -> bool:
        """Check if a stored fact has expired and needs rechecking online."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            row = conn.execute("""
                SELECT fact_id, is_time_sensitive, expires_at FROM facts
                WHERE (fact_id = ? OR lower(topic) = lower(?))
            """, (topic_or_id, topic_or_id)).fetchone()

            if not row:
                return True  # If unknown, needs search

            if row["is_time_sensitive"] and row["expires_at"] < now_iso:
                return True

        return False

    def list_topics(self) -> list[str]:
        """List all topics present in the knowledge base."""
        with self._connect() as conn:
            rows = conn.execute("SELECT DISTINCT topic FROM facts ORDER BY topic").fetchall()
            return [r["topic"] for r in rows]

    def delete_fact(self, fact_id: str) -> bool:
        """Delete a fact by its ID."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM facts WHERE fact_id = ?", (fact_id,))
            return cursor.rowcount > 0

    def clear_expired(self) -> int:
        """Remove expired facts from storage."""
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM facts WHERE expires_at < ?", (now_iso,))
            return cursor.rowcount

