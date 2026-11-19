"""Grounded summarizer synthesizing key facts and allegations without filler."""

from __future__ import annotations

import re
from typing import Any, Sequence

from web.models import ExtractedArticle


class GroundedSummarizer:
    """Produces direct, grounded factual summaries from extracted web articles."""

    def __init__(self, model: Any | None = None) -> None:
        self.model = model

    def summarize(
        self,
        query: str,
        articles: Sequence[ExtractedArticle],
        max_sentences: int = 4,
    ) -> str:
        """Synthesize a grounded summary of findings."""
        if not articles:
            return "No verified information could be retrieved from online sources."

        # If LLM model is available, use it with a strict grounding prompt
        if self.model is not None and hasattr(self.model, "generate"):
            try:
                llm_summary = self._summarize_with_model(query, articles)
                if llm_summary and len(llm_summary) > 30:
                    return llm_summary
            except Exception:
                pass

        # Extractive factual summarization
        return self._extractive_summary(query, articles, max_sentences)

    def _summarize_with_model(
        self,
        query: str,
        articles: Sequence[ExtractedArticle],
    ) -> str | None:
        context_parts: list[str] = []
        for idx, art in enumerate(articles[:3], 1):
            snippet = art.text[:1200]
            context_parts.append(f"[Source {idx}: {art.title} ({art.domain})]\n{snippet}\n")

        evidence = "\n".join(context_parts)
        prompt = (
            f"You are synthesizing web research to answer this question: {query}\n\n"
            f"Ground your answer EXCLUSIVELY in the following verified source text. "
            f"Rules:\n"
            f"1. Be direct and concise.\n"
            f"2. Separate confirmed facts from ongoing allegations or lawsuits.\n"
            f"3. Do not start with generic pleasantries or filler.\n"
            f"4. Never say 'as of my last update' or 'if you have more details'.\n\n"
            f"Evidence:\n{evidence}\n\n"
            f"Grounded Answer:"
        )

        resp = self.model.generate(prompt=prompt, system_prompt="You are a precise, factual research synthesizer.")
        cleaned = resp.strip() if isinstance(resp, str) else None
        return cleaned

    def _extractive_summary(
        self,
        query: str,
        articles: Sequence[ExtractedArticle],
        max_sentences: int = 4,
    ) -> str:
        query_words = set(re.findall(r"\w+", query.lower()))
        stop_words = {
            "a", "an", "the", "and", "or", "in", "on", "at", "to", "for", "of",
            "with", "is", "are", "was", "were", "what", "how", "who", "why",
            "did", "does", "about", "from", "by", "that", "this", "can", "you",
        }
        keywords = {w for w in query_words if w not in stop_words and len(w) > 2}

        candidate_sentences: list[tuple[float, str]] = []

        for art in articles[:4]:
            # Split article text into sentences
            raw_sentences = re.split(r"(?<=[.!?])\s+", art.text)
            for s in raw_sentences:
                clean_s = s.strip()
                if len(clean_s) < 30 or len(clean_s) > 300:
                    continue

                # Filter out obvious boilerplate sentences
                lowered_s = clean_s.lower()
                if any(bp in lowered_s for bp in ("subscribe", "cookie policy", "sign up", "terms of use")):
                    continue

                sentence_words = set(re.findall(r"\w+", lowered_s))
                overlap = len(keywords.intersection(sentence_words))

                # Boost sentences containing numbers, dates, or key action verbs
                has_digits = bool(re.search(r"\d+", clean_s))
                boost = 1.3 if has_digits else 1.0

                score = (overlap * boost) / max(len(keywords), 1)
                if overlap > 0:
                    candidate_sentences.append((score, clean_s))

        if not candidate_sentences:
            # Fall back to first coherent paragraph of the top article
            top = articles[0]
            paragraphs = [p.strip() for p in top.text.split("\n") if len(p.strip()) > 40]
            return paragraphs[0] if paragraphs else f"Found information regarding {query}."

        candidate_sentences.sort(key=lambda x: x[0], reverse=True)

        # Select top non-redundant sentences
        selected: list[str] = []
        for _, s in candidate_sentences:
            if not any(self._is_similar(s, existing) for existing in selected):
                selected.append(s)
            if len(selected) >= max_sentences:
                break

        return " ".join(selected)

    @staticmethod
    def _is_similar(s1: str, s2: str) -> bool:
        w1 = set(s1.lower().split())
        w2 = set(s2.lower().split())
        inter = len(w1.intersection(w2))
        union = len(w1.union(w2))
        return (inter / max(union, 1)) > 0.65

