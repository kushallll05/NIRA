
import math
import re
from collections import Counter
from typing import Any

from memory.models import Memory
from memory.store import MemoryStore


class MemoryRetriever:
    """Rank memories using lexical relevance and importance."""

    STOP_WORDS = {
        "a", "an", "the", "is", "am", "are", "was", "were",
        "be", "been", "being", "i", "me", "my", "mine", "you",
        "your", "yours", "we", "our", "ours", "he", "she", "it",
        "they", "them", "this", "that", "these", "those", "to",
        "of", "in", "on", "at", "for", "from", "with", "about",
        "and", "or", "but", "if", "then", "so", "as", "by",
        "do", "does", "did", "have", "has", "had", "can", "could",
        "would", "should", "will", "just", "really", "very",
        "what", "when", "where", "who", "why", "how",
    }

    def __init__(
        self,
        store: MemoryStore,
        semantic_store: Any | None = None,
    ) -> None:
        self.store = store
        self.semantic_store = semantic_store

    def search(self, query: str, limit: int = 5) -> list[Memory]:
        """Return relevant memories and record successful retrievals."""

        if limit <= 0 or not query or not query.strip():
            return []

        candidates = self.store.list_memories()
        if not candidates:
            return []

        # Query semantic vector similarities if semantic store is attached
        semantic_scores: dict[str, float] = {}
        if self.semantic_store is not None:
            try:
                hits = self.semantic_store.search(
                    query=query,
                    limit=max(limit * 3, 15),
                    min_score=0.15,
                )
                semantic_scores = dict(hits)
            except Exception:
                pass

        query_terms = self._tokenize(query)

        document_frequency: Counter[str] = Counter()
        tokenized_memories: list[tuple[Memory, set[str]]] = []

        for memory in candidates:
            terms = self._tokenize(memory.content)
            tokenized_memories.append((memory, terms))
            document_frequency.update(terms)

        total_documents = len(tokenized_memories)
        scored_memories: list[tuple[float, int, Memory]] = []

        for index, (memory, memory_terms) in enumerate(
            tokenized_memories
        ):
            matching_terms = query_terms & memory_terms
            sem_score = semantic_scores.get(memory.memory_id, 0.0)

            if not matching_terms and sem_score < 0.20:
                continue

            lexical_relevance = 0.0
            if matching_terms:
                relevance = sum(
                    math.log(
                        1 + total_documents / document_frequency[term]
                    )
                    for term in matching_terms
                )
                coverage = len(matching_terms) / len(query_terms) if query_terms else 0.0
                lexical_relevance = relevance * (0.5 + coverage)

            # Hybrid score fusing lexical and dense semantic embeddings
            combined_relevance = (0.6 * lexical_relevance) + (0.4 * sem_score * 3.0)

            importance = max(
                0.0, min(1.0, float(memory.importance))
            )
            score = combined_relevance * (0.9 + 0.1 * importance)

            scored_memories.append((score, index, memory))

        scored_memories.sort(
            key=lambda item: (-item[0], item[1])
        )

        results = [
            memory
            for _, _, memory in scored_memories[:limit]
        ]

        # Track memories returned to the caller.
        mark_accessed = getattr(self.store, "mark_accessed", None)

        if callable(mark_accessed):
            for memory in results:
                try:
                    mark_accessed(memory.memory_id)
                except Exception:
                    # A tracking failure must not break retrieval.
                    continue

        return results

    @classmethod
    def _tokenize(cls, text: str) -> set[str]:
        """Normalize text and remove low-information terms."""

        terms = re.findall(r"\b[a-zA-Z0-9]+\b", text.casefold())
        return {
            term for term in terms
            if term not in cls.STOP_WORDS and len(term) > 1
        }
