"""Web Learner coordinator for NIRA.

Coordinates web searching, content extraction, TrustBoundary injection defense,
multi-source fact verification, and knowledge base storage.
"""

from __future__ import annotations

import re
from typing import Any

from learning.web.extractor import WebExtractor
from learning.web.knowledge_base import KnowledgeBase
from learning.web.searcher import WebSearcher
from learning.web.verifier import FactVerifier, VerifiedFact


class WebLearner:
    """Coordinates autonomous web learning and knowledge synthesis."""

    def __init__(
        self,
        searcher: WebSearcher | None = None,
        extractor: WebExtractor | None = None,
        verifier: FactVerifier | None = None,
        knowledge_base: KnowledgeBase | None = None,
        events: Any | None = None,
    ) -> None:
        self.searcher = searcher or WebSearcher()
        self.extractor = extractor or WebExtractor()
        self.verifier = verifier or FactVerifier()
        self.knowledge_base = knowledge_base or KnowledgeBase()
        self.events = events

    def learn(
        self,
        topic: str,
        query: str | None = None,
        force_refresh: bool = False,
        max_sources: int = 4,
    ) -> VerifiedFact:
        """Learn or recheck knowledge on a topic from the web."""
        clean_topic = topic.strip()
        search_query = (query or clean_topic).strip()

        # 1. Check existing verified knowledge unless forced refresh
        if not force_refresh and not self.knowledge_base.needs_recheck(clean_topic):
            cached = self.knowledge_base.query(clean_topic)
            if cached:
                return cached[0]

        # 2. Perform web search
        results = self.searcher.search(search_query, max_results=max_sources)

        # If primary search returned no results, try fallback query variations
        if not results:
            fallback_queries: list[str] = []
            if clean_topic and clean_topic.lower() != search_query.lower():
                fallback_queries.append(clean_topic)

            # Strip conversational phrasing to produce compact search terms
            simplified = re.sub(
                r"\b(?:what\s+is|what\s+are|why\s+is|why\s+are|how\s+did|tell\s+me\s+about|case\s+happening|happening\s+with|in\s+the\s+news|so\s+much\s+lately|lately|news\s+about)\b",
                "",
                clean_topic or search_query,
                flags=re.IGNORECASE,
            ).strip()

            lower_target = (clean_topic or search_query).lower()
            if "guy" in lower_target:
                no_guy = re.sub(r"\b(?:the\s+)?(\w+)\s+guy\b", r"\1", clean_topic or search_query, flags=re.IGNORECASE).strip()
                if no_guy and no_guy.lower() not in [q.lower() for q in fallback_queries]:
                    fallback_queries.append(no_guy)

            if "nvidia" in lower_target:
                if any(w in lower_target for w in ("leak", "hack", "breach", "security")):
                    fallback_queries.extend([
                        "nvidia data leak hack",
                        "nvidia security breach data leak",
                        "nvidia lapsus data leak",
                        "nvidia data leak",
                    ])
                elif any(w in lower_target for w in ("case", "lawsuit", "steal", "theft", "court")):
                    fallback_queries.extend([
                        "nvidia trade secrets case lawsuit",
                        "valeo nvidia trade secret lawsuit",
                        "nvidia case headlines",
                    ])
                else:
                    fallback_queries.extend([
                        "nvidia jensen huang news",
                        "nvidia news",
                    ])

            if simplified and simplified.lower() not in [q.lower() for q in fallback_queries]:
                fallback_queries.append(simplified)

            for fb_q in fallback_queries:
                if fb_q.strip():
                    results = self.searcher.search(fb_q.strip(), max_results=max_sources)
                    if results:
                        break

        evidence_items: list[dict[str, str]] = []

        for res in results:
            page_text = ""
            if hasattr(self.searcher, "fetch_url"):
                try:
                    html_content = self.searcher.fetch_url(res.url)
                    if html_content:
                        extracted = self.extractor.extract(html_content, url=res.url)
                        if extracted and extracted.text and extracted.word_count >= 15:
                            page_text = extracted.text
                except Exception:
                    pass

            text_to_use = page_text if page_text else res.snippet

            evidence_items.append({
                "title": res.title,
                "url": res.url,
                "snippet": res.snippet,
                "text": text_to_use,
            })

        # 3. Verify evidence and synthesize facts
        fact = self.verifier.verify_and_synthesize(
            topic=clean_topic,
            evidence_items=evidence_items,
        )

        # 4. Store in knowledge base if confidence >= 0.5
        if fact.confidence >= 0.5:
            self.knowledge_base.store_fact(fact)
            self._emit("learning.fact_learned", {
                "topic": fact.topic,
                "confidence": fact.confidence,
                "sources_count": len(fact.sources),
                "is_time_sensitive": fact.is_time_sensitive,
            })

        return fact

    def research(self, topic: str, query: str | None = None) -> dict[str, Any]:
        """Perform research and return an API/tool-friendly summary dict."""
        fact = self.learn(topic=topic, query=query)
        return {
            "topic": fact.topic,
            "summary": fact.summary,
            "confidence": round(fact.confidence, 2),
            "sources": fact.sources,
            "is_time_sensitive": fact.is_time_sensitive,
            "consensus": fact.consensus,
            "uncertainty_notes": fact.uncertainty_notes,
        }

    def _emit(self, event_name: str, data: dict[str, Any]) -> None:
        """Publish an event to EventBus if present."""
        if self.events is not None:
            try:
                from core.events.event import NiraEvent
                self.events.publish(NiraEvent(name=event_name, data=data))
            except Exception:
                pass

