from memory.models import Memory
from memory.retriever import MemoryRetriever
from memory.store import MemoryStore


class MemoryManager:
    """
    High-level interface for Nira's memory system.
    """

    def __init__(
        self,
        store: MemoryStore | None = None,
    ) -> None:
        self.store = store or MemoryStore()
        self.retriever = MemoryRetriever(self.store)

    def remember(
        self,
        content: str,
        memory_type: str = "general",
        importance: float = 0.5,
        metadata: dict | None = None,
    ) -> Memory:
        """Create and persist a new memory."""

        memory = Memory(
            content=content,
            memory_type=memory_type,
            importance=importance,
            metadata=metadata or {},
        )

        self.store.save(memory)

        return memory

    def get(
        self,
        memory_id: str,
    ) -> Memory | None:
        """Retrieve a specific memory by ID."""

        return self.store.get(memory_id)

    def search(
        self,
        query: str,
        limit: int = 5,
    ) -> list[Memory]:
        """Retrieve memories relevant to a query."""

        return self.retriever.search(
            query=query,
            limit=limit,
        )