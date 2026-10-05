import re

from memory.models import Memory
from memory.store import MemoryStore


class MemoryRetriever:
    """
    Retrieves memories relevant to a query.

    The current implementation uses lightweight lexical
    matching. The retrieval interface can later be backed
    by semantic embeddings without changing callers.
    """

    def __init__(
        self,
        store: MemoryStore,
    ) -> None:
        self.store = store

    def search(
        self,
        query: str,
        limit: int = 5,
    ) -> list[Memory]:
        """
        Return memories that are relevant to the query.
        """

        query_terms = self._tokenize(query)

        if not query_terms:
            return []

        candidates = self.store.list_memories()

        scored_memories: list[tuple[float, Memory]] = []

        for memory in candidates:
            memory_terms = self._tokenize(memory.content)

            if not memory_terms:
                continue

            matching_terms = query_terms.intersection(
                memory_terms
            )

            if not matching_terms:
                continue

            score = (
                len(matching_terms)
                / len(query_terms)
            )

            scored_memories.append(
                (score, memory)
            )

        scored_memories.sort(
            key=lambda item: (
                item[0],
                item[1].importance,
            ),
            reverse=True,
        )

        return [
            memory
            for _, memory in scored_memories[:limit]
        ]

    @staticmethod
    def _tokenize(text: str) -> set[str]:
        """Convert text into normalized searchable terms."""

        return set(
            re.findall(
                r"\b[a-zA-Z0-9]+\b",
                text.lower(),
            )
        )