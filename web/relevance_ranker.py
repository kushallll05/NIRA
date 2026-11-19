"""Relevance ranker for filtering and scoring search results and extracted articles."""

from __future__ import annotations

import re
from typing import Sequence
from urllib.parse import urlparse

from web.models import ExtractedArticle, SearchResultItem


class RelevanceRanker:
    """Scores and filters search results and articles based on query alignment."""

    SPAM_DOMAINS = {
        "spam.com",
        "contentfarm.net",
        "scraper.org",
        "pinterest.com",
    }

    def __init__(self, min_score: float = 0.1) -> None:
        self.min_score = min_score

    def rank_search_results(
        self,
        query: str,
        items: Sequence[SearchResultItem],
    ) -> list[SearchResultItem]:
        """Score and sort search result items."""
        query_terms = self._tokenize(query)
        if not query_terms:
            return list(items)

        scored_items: list[tuple[float, SearchResultItem]] = []

        for item in items:
            domain = item.domain
            if any(spam in domain for spam in self.SPAM_DOMAINS):
                continue

            score = self._compute_result_score(query_terms, item)
            item.score = round(score, 3)
            if score >= self.min_score:
                scored_items.append((score, item))

        scored_items.sort(key=lambda x: x[0], reverse=True)
        return [item for _, item in scored_items]

    def rank_articles(
        self,
        query: str,
        articles: Sequence[ExtractedArticle],
    ) -> list[ExtractedArticle]:
        """Rank extracted articles by relevance to the query."""
        query_terms = self._tokenize(query)
        if not query_terms:
            return list(articles)

        scored: list[tuple[float, ExtractedArticle]] = []

        for article in articles:
            # Skip articles that are too brief or flagged with critical injection
            if article.word_count < 15:
                continue

            title_terms = self._tokenize(article.title)
            text_sample = article.text[:5000]
            body_terms = self._tokenize(text_sample)

            title_matches = sum(1 for t in query_terms if t in title_terms)
            body_matches = sum(1 for t in query_terms if t in body_terms)

            # Title matches carry 3x weight
            total_matches = (title_matches * 3.0) + min(body_matches, len(query_terms) * 2)
            max_possible = len(query_terms) * 5.0
            score = total_matches / max(max_possible, 1.0)

            # Penalize injection risk slightly
            if article.has_injection_risk:
                score *= 0.5

            if score >= self.min_score:
                scored.append((score, article))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [art for _, art in scored]

    def _compute_result_score(
        self,
        query_terms: list[str],
        item: SearchResultItem,
    ) -> float:
        title_terms = self._tokenize(item.title)
        snippet_terms = self._tokenize(item.snippet)
        url_terms = self._tokenize(item.url)

        title_overlap = sum(1 for t in query_terms if t in title_terms)
        snippet_overlap = sum(1 for t in query_terms if t in snippet_terms)
        url_overlap = sum(1 for t in query_terms if t in url_terms)

        # Weighted score: title (40%), snippet (40%), URL (20%)
        t_score = title_overlap / max(len(query_terms), 1)
        s_score = snippet_overlap / max(len(query_terms), 1)
        u_score = url_overlap / max(len(query_terms), 1)

        raw_score = (t_score * 0.4) + (s_score * 0.4) + (u_score * 0.2)

        # Provider bonus if already provided
        if item.score > 0.0:
            raw_score = (raw_score * 0.7) + (item.score * 0.3)

        return min(raw_score, 1.0)

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        cleaned = re.sub(r"[^\w\s]", " ", text.lower())
        tokens = cleaned.split()
        stop_words = {
            "a", "an", "the", "and", "or", "in", "on", "at", "to", "for", "of",
            "with", "is", "are", "was", "were", "what", "how", "who", "why",
            "did", "does", "about", "from", "by", "that", "this",
        }
        return [t for t in tokens if len(t) > 1 and t not in stop_words]

