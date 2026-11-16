"""Unit tests for semantic vector embeddings and hybrid memory retrieval."""

from pathlib import Path
import numpy as np
import pytest

from memory.manager import MemoryManager
from memory.retriever import MemoryRetriever
from memory.semantic import SemanticMemoryStore, TextEmbedder
from memory.store import MemoryStore


class TestTextEmbedder:
    def test_embedding_shape_and_normalization(self):
        embedder = TextEmbedder(dim=128)
        vec = embedder.embed("Python programming language")
        assert isinstance(vec, np.ndarray)
        assert vec.shape == (128,)
        assert vec.dtype == np.float32
        # L2 norm of unit vector should be approximately 1.0
        assert np.isclose(np.linalg.norm(vec), 1.0, atol=1e-4)

    def test_semantic_similarity_ranking(self):
        embedder = TextEmbedder(dim=128)
        v_base = embedder.embed("developer building software applications")
        v_related = embedder.embed("software development programming code")
        v_unrelated = embedder.embed("baking chocolate cake recipe dessert")

        sim_related = float(np.dot(v_base, v_related))
        sim_unrelated = float(np.dot(v_base, v_unrelated))

        assert sim_related > sim_unrelated
        assert sim_related > 0.40


class TestSemanticMemoryStore:
    def test_store_and_search_vectors(self, tmp_path: Path):
        db_path = tmp_path / "semantic.db"
        store = SemanticMemoryStore(database_path=db_path)
        assert store.count() == 0

        store.index_memory("mem1", "I really love mountain biking on weekends")
        store.index_memory("mem2", "The server database is PostgreSQL 16")
        store.index_memory("mem3", "Road cycling and bicycle maintenance tips")

        assert store.count() == 3

        # Search for bike / cycling concept
        results = store.search("biking and cycling outdoors", limit=2)
        assert len(results) > 0
        top_id, top_score = results[0]
        # mem1 or mem3 should be top ranked over database postgres
        assert top_id in ("mem1", "mem3")
        assert top_score > 0.30

        # Deletion
        assert store.delete_memory("mem2")
        assert store.count() == 2


class TestHybridMemoryRetrieval:
    def test_hybrid_retrieval_finds_conceptual_matches(self, tmp_path: Path):
        store = MemoryStore(database_path=str(tmp_path / "lexical.db"))
        sem_store = SemanticMemoryStore(database_path=tmp_path / "semantic.db")
        mgr = MemoryManager(store=store, semantic_store=sem_store)

        # Store memories with different topics
        m1 = mgr.remember("Kushal enjoys developing python automation algorithms", memory_type="preference", importance=0.9)
        m2 = mgr.remember("The weather in Bangalore is rainy today", memory_type="general", importance=0.5)

        # Search with related vocabulary
        hits = mgr.search("python programming development", limit=2)
        assert len(hits) >= 1
        assert hits[0].memory_id == m1.memory_id

