
from memory.models import Memory
from memory.retriever import MemoryRetriever
from memory.semantic import SemanticMemoryStore
from memory.store import MemoryStore


class MemoryManager:
    """High-level interface for Nira's memory system."""

    def __init__(
        self,
        store: MemoryStore | None = None,
        semantic_store: SemanticMemoryStore | None = None,
    ) -> None:
        self.store = store or MemoryStore()
        if semantic_store is not None:
            self.semantic_store = semantic_store
        elif hasattr(self.store, "database_path"):
            sem_path = self.store.database_path.parent / "semantic_memory.db"
            self.semantic_store = SemanticMemoryStore(database_path=sem_path)
        else:
            self.semantic_store = SemanticMemoryStore()

        self.retriever = MemoryRetriever(
            store=self.store,
            semantic_store=self.semantic_store,
        )

    @staticmethod
    def _normalize(content: str) -> str:
        """Normalize text for exact duplicate comparisons."""
        return " ".join(content.casefold().split()).strip(" .!?")

    def remember(
        self,
        content: str,
        memory_type: str = "general",
        importance: float = 0.5,
        metadata: dict | None = None,
    ) -> Memory:
        """Save a memory, avoiding exact duplicates."""

        content = content.strip()
        if not content:
            raise ValueError("Memory content cannot be empty.")

        normalized = self._normalize(content)
        incoming_metadata = dict(metadata or {})

        # Inspect stored records directly. Duplicate detection should
        # not mark memories as accessed through the retrieval pipeline.
        candidates = self.store.list_memories(limit=10_000)

        for existing in candidates:
            if (
                existing.memory_type == memory_type
                and self._normalize(existing.content) == normalized
            ):
                # Preserve the original record and merge non-conflicting
                # metadata keys from the new observation.
                merged_metadata = dict(existing.metadata)
                merged_metadata.update(incoming_metadata)

                if merged_metadata != existing.metadata:
                    existing.metadata = merged_metadata
                    existing.importance = max(
                        existing.importance,
                        float(importance),
                    )
                    self.store.save(existing)
                    if self.semantic_store:
                        try:
                            self.semantic_store.index_memory(existing.memory_id, existing.content)
                        except Exception:
                            pass

                return existing

        memory = Memory(
            content=content,
            memory_type=memory_type,
            importance=importance,
            metadata=incoming_metadata,
        )
        self.store.save(memory)
        if self.semantic_store:
            try:
                self.semantic_store.index_memory(memory.memory_id, memory.content)
            except Exception:
                pass
        return memory

    def get(self, memory_id: str) -> Memory | None:
        """Retrieve a specific memory by ID."""
        return self.store.get(memory_id)

    def search(
        self,
        query: str,
        limit: int = 5,
    ) -> list[Memory]:
        """Retrieve memories relevant to a query."""
        return self.retriever.search(query=query, limit=limit)
