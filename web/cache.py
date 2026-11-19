"""Caching layer for search results and fetched web pages."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import sqlite3
from typing import Any

from web.models import ExtractedArticle, SearchResultItem


class WebCache:
    """Provides memory and SQLite-backed caching with TTL expiration."""

    def __init__(self, db_path: str = ":memory:", default_ttl_seconds: int = 3600) -> None:
        self.default_ttl = default_ttl_seconds
        self.mem_search: dict[str, tuple[float, list[SearchResultItem]]] = {}
        self.mem_articles: dict[str, tuple[float, ExtractedArticle]] = {}
        self.db_path = db_path
        self._init_db()

    def _init_db(self) -> None:
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS search_cache (
                        query_hash TEXT PRIMARY KEY,
                        query TEXT,
                        results_json TEXT,
                        created_at REAL,
                        ttl REAL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS article_cache (
                        url_hash TEXT PRIMARY KEY,
                        url TEXT,
                        article_json TEXT,
                        created_at REAL,
                        ttl REAL
                    )
                    """
                )
        except Exception:
            pass

    @staticmethod
    def _hash_key(key: str) -> str:
        return hashlib.sha256(key.strip().lower().encode("utf-8")).hexdigest()

    def get_search(self, query: str) -> list[SearchResultItem] | None:
        now = datetime.now(timezone.utc).timestamp()
        key_hash = self._hash_key(query)

        # 1. In-memory check
        if key_hash in self.mem_search:
            exp, items = self.mem_search[key_hash]
            if now < exp:
                return items
            del self.mem_search[key_hash]

        # 2. SQLite check
        try:
            with sqlite3.connect(self.db_path) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT results_json, created_at, ttl FROM search_cache WHERE query_hash = ?",
                    (key_hash,),
                )
                row = cur.fetchone()
                if row:
                    results_json, created_at, ttl = row
                    if now < created_at + ttl:
                        data = json.loads(results_json)
                        items = [SearchResultItem(**item) for item in data]
                        self.mem_search[key_hash] = (created_at + ttl, items)
                        return items
                    else:
                        conn.execute("DELETE FROM search_cache WHERE query_hash = ?", (key_hash,))
        except Exception:
            pass

        return None

    def set_search(
        self,
        query: str,
        results: list[SearchResultItem],
        ttl_seconds: int | None = None,
    ) -> None:
        ttl = ttl_seconds if ttl_seconds is not None else self.default_ttl
        now = datetime.now(timezone.utc).timestamp()
        key_hash = self._hash_key(query)

        self.mem_search[key_hash] = (now + ttl, results)

        try:
            data = [r.to_dict() for r in results]
            results_json = json.dumps(data)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO search_cache (query_hash, query, results_json, created_at, ttl)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (key_hash, query, results_json, now, ttl),
                )
        except Exception:
            pass

    def get_article(self, url: str) -> ExtractedArticle | None:
        now = datetime.now(timezone.utc).timestamp()
        url_hash = self._hash_key(url)

        if url_hash in self.mem_articles:
            exp, article = self.mem_articles[url_hash]
            if now < exp:
                return article
            del self.mem_articles[url_hash]

        try:
            with sqlite3.connect(self.db_path) as conn:
                cur = conn.cursor()
                cur.execute(
                    "SELECT article_json, created_at, ttl FROM article_cache WHERE url_hash = ?",
                    (url_hash,),
                )
                row = cur.fetchone()
                if row:
                    article_json, created_at, ttl = row
                    if now < created_at + ttl:
                        data = json.loads(article_json)
                        # Remove non-init properties if present
                        data.pop("domain", None)
                        article = ExtractedArticle(**data)
                        self.mem_articles[url_hash] = (created_at + ttl, article)
                        return article
                    else:
                        conn.execute("DELETE FROM article_cache WHERE url_hash = ?", (url_hash,))
        except Exception:
            pass

        return None

    def set_article(
        self,
        url: str,
        article: ExtractedArticle,
        ttl_seconds: int | None = None,
    ) -> None:
        ttl = ttl_seconds if ttl_seconds is not None else (self.default_ttl * 4)  # 4x longer for articles
        now = datetime.now(timezone.utc).timestamp()
        url_hash = self._hash_key(url)

        self.mem_articles[url_hash] = (now + ttl, article)

        try:
            article_dict = article.to_dict()
            article_dict.pop("domain", None)
            article_json = json.dumps(article_dict)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO article_cache (url_hash, url, article_json, created_at, ttl)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (url_hash, url, article_json, now, ttl),
                )
        except Exception:
            pass

    def clear(self) -> None:
        self.mem_search.clear()
        self.mem_articles.clear()
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("DELETE FROM search_cache")
                conn.execute("DELETE FROM article_cache")
        except Exception:
            pass

