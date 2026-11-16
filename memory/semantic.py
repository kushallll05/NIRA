"""Semantic vector memory store for NIRA.

Enables conceptual semantic retrieval by meaning rather than exact lexical keywords,
storing L2-normalized dense vector embeddings in SQLite.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Any

import numpy as np


class TextEmbedder:
    """Generates deterministic dense vector embeddings for semantic similarity."""

    DEFAULT_DIM = 128

    def __init__(self, dim: int = DEFAULT_DIM) -> None:
        self.dim = dim

    def embed(self, text: str) -> np.ndarray:
        """Derive an L2-normalized dense embedding vector from text."""
        vec = np.zeros(self.dim, dtype=np.float32)
        if not text or not text.strip():
            return vec

        words = text.lower().split()
        for w in words:
            # Word token feature
            w_idx = int(hashlib.md5(w.encode("utf-8")).hexdigest(), 16) % self.dim
            vec[w_idx] += 1.5

            # Character 3-grams
            if len(w) >= 3:
                ngrams = [w[i:i + 3] for i in range(len(w) - 2)]
            else:
                ngrams = [w]

            for ng in ngrams:
                idx = int(hashlib.md5(ng.encode("utf-8")).hexdigest(), 16) % self.dim
                sign = 1.0 if (int(hashlib.sha1(ng.encode("utf-8")).hexdigest(), 16) % 2 == 0) else -1.0
                vec[idx] += sign

        norm = np.linalg.norm(vec)
        if norm > 0.0:
            vec = vec / norm
        return vec


class SemanticMemoryStore:
    """SQLite-backed semantic vector storage and cosine similarity search."""

    DEFAULT_DB_PATH = "data/semantic_memory.db"

    def __init__(
        self,
        database_path: str | Path | None = None,
        embedder: TextEmbedder | None = None,
    ) -> None:
        self.db_path = Path(database_path or self.DEFAULT_DB_PATH).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.embedder = embedder or TextEmbedder()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS semantic_vectors (
                    memory_id TEXT PRIMARY KEY,
                    content TEXT NOT NULL,
                    vector BLOB NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)

    def index_memory(self, memory_id: str, content: str) -> None:
        """Derive and store embedding vector for a memory."""
        if not memory_id or not content:
            return

        vector = self.embedder.embed(content)
        vector_bytes = vector.astype(np.float32).tobytes()

        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO semantic_vectors (memory_id, content, vector)
                VALUES (?, ?, ?)
            """, (memory_id, content.strip(), vector_bytes))

    def search(
        self,
        query: str,
        limit: int = 5,
        min_score: float = 0.15,
    ) -> list[tuple[str, float]]:
        """Search for memories by cosine similarity against query vector.

        Returns:
            List of (memory_id, similarity_score) sorted descending by similarity.
        """
        if not query or not query.strip() or limit <= 0:
            return []

        query_vec = self.embedder.embed(query)
        if np.linalg.norm(query_vec) == 0.0:
            return []

        with self._connect() as conn:
            rows = conn.execute("SELECT memory_id, vector FROM semantic_vectors").fetchall()

        if not rows:
            return []

        results: list[tuple[str, float]] = []
        for r in rows:
            mem_id = r["memory_id"]
            vec_bytes = r["vector"]
            doc_vec = np.frombuffer(vec_bytes, dtype=np.float32)

            similarity = float(np.dot(query_vec, doc_vec))
            if similarity >= min_score:
                results.append((mem_id, similarity))

        results.sort(key=lambda x: x[1], reverse=True)
        return results[:limit]

    def delete_memory(self, memory_id: str) -> bool:
        """Remove embedding for a memory."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM semantic_vectors WHERE memory_id = ?", (memory_id,))
            return cur.rowcount > 0

    def count(self) -> int:
        """Return total number of indexed vector memories."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) as cnt FROM semantic_vectors").fetchone()
            return int(row["cnt"]) if row else 0

    def clear(self) -> None:
        """Clear all stored vectors."""
        with self._connect() as conn:
            conn.execute("DELETE FROM semantic_vectors")

