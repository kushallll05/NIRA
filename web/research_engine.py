"""Multi-source research engine orchestrating web intelligence."""

from __future__ import annotations

import re

from web.browser_fallback import BrowserFallbackFetcher
from web.cache import WebCache
from web.citation_manager import CitationManager
from web.content_extractor import ContentExtractor
from web.models import ExtractedArticle, ResearchReport, VerifiedClaim
from web.page_fetcher import PageFetcher
from web.relevance_ranker import RelevanceRanker
from web.search_engine import WebSearchEngine
from web.source_verifier import SourceVerifier
from web.summarizer import GroundedSummarizer


class WebResearchEngine:
    """Coordinates search, page extraction, verification, ranking, and grounded reporting."""

    TIME_SENSITIVE_PATTERNS = (
        r"\b(?:latest|recent|current|today|yesterday|now|this\s+week|this\s+month|this\s+year|202[4-9])\b",
        r"\b(?:what(?:'s|\s+is)\s+happening|happening\s+with|news\s+about|in\s+the\s+news)\b",
        r"\b(?:case\s+happening|legal\s+case|lawsuit|data\s+leak|breach|hack)\b",
        r"\b(?:who\s+won|score\s+of|match\s+result|stock\s+price|market\s+cap|weather)\b",
        r"\b(?:version\s+of|latest\s+version|release\s+date|announced|unveiled)\b",
        r"\b(?:find\s+(?:\w+\s+)?sources|research|look\s+up|search\s+(?:the\s+)?web|scrape)\b",
    )

    STABLE_KNOWLEDGE_PATTERNS = (
        r"^(?:explain|how\s+does|how\s+do|what\s+is|what\s+are)\s+(?:a|an|the\s+concept\s+of)?\s*(?:neural\s+network|photosynthesis|gravity|quantum\s+entanglement|recursion|binary\s+search|mitochondria)\b",
    )

    def __init__(
        self,
        search_engine: WebSearchEngine | None = None,
        page_fetcher: PageFetcher | None = None,
        content_extractor: ContentExtractor | None = None,
        ranker: RelevanceRanker | None = None,
        verifier: SourceVerifier | None = None,
        summarizer: GroundedSummarizer | None = None,
        cache: WebCache | None = None,
        browser_fallback: BrowserFallbackFetcher | None = None,
    ) -> None:
        self.cache = cache or WebCache()
        self.search_engine = search_engine or WebSearchEngine(cache=self.cache)
        self.page_fetcher = page_fetcher or PageFetcher()
        self.content_extractor = content_extractor or ContentExtractor()
        self.ranker = ranker or RelevanceRanker()
        self.verifier = verifier or SourceVerifier()
        self.summarizer = summarizer or GroundedSummarizer()
        self.browser_fallback = browser_fallback

    SELF_OR_STATUS_PATTERNS = (
        r"\b(?:you|your|yours|ur|nira)\b",
        r"^(?:(?:whats?|what\s+is|what's|check|show)\s+)?(?:the\s+|my\s+|ur\s+|your\s+)?(?:current\s+)?status\b",
        r"\b(?:my\b.*?\b(?:password|pin|name|email|phone|credit|credits)|tavily\s+(?:credit|credits|balance|quota))\b",
    )

    EXPLICIT_WEB_PATTERNS = (
        r"https?://",
        r"\b(?:ch?eck(?:\s+the)?\s+(?:web|online|internet)|search\s+(?:the\s+)?(?:web|online|internet)|look\s+(?:it\s+)?up\s+online|find\s+(?:\w+\s+)?sources|find\s+(?:more\s+)?info(?:rmation)?|scrape)\b",
    )

    def should_research(self, query: str) -> bool:
        """Determine whether online research is required for a user query."""
        clean = query.strip().lower()
        if not clean:
            return False

        # Never run background web research for self/assistant/status/personal-memory questions
        # unless the user explicitly asks to search the web or passes a URL.
        has_explicit_web = any(re.search(pat, clean) for pat in self.EXPLICIT_WEB_PATTERNS)
        if not has_explicit_web and any(re.search(pat, clean) for pat in self.SELF_OR_STATUS_PATTERNS):
            return False

        # If it matches stable conceptual knowledge and doesn't ask for recent developments
        if any(re.search(pat, clean) for pat in self.STABLE_KNOWLEDGE_PATTERNS):
            if not any(re.search(pat, clean) for pat in self.TIME_SENSITIVE_PATTERNS):
                return False

        # If it explicitly matches time-sensitive or search triggers
        return any(re.search(pat, clean) for pat in self.TIME_SENSITIVE_PATTERNS)

    def research(
        self,
        query: str,
        topic: str | None = None,
        max_sources: int = 4,
        force_refresh: bool = False,
    ) -> ResearchReport:
        """Execute the end-to-end multi-source research workflow."""
        clean_query = query.strip()
        effective_topic = (topic or clean_query).strip()

        # Direct URL research: if query contains a URL, fetch and extract it directly
        url_match = re.search(r"https?://[^\s<>'\"]+", clean_query)
        if url_match:
            direct_url = url_match.group(0)
            page = self.page_fetcher.fetch(direct_url)
            if (not page.is_success or len(page.html_content) < 200) and self.browser_fallback:
                if self.browser_fallback.is_available():
                    page = self.browser_fallback.fetch(direct_url)
            if page.is_success:
                art = self.content_extractor.extract(page, url=direct_url)
                citation_mgr = CitationManager()
                citation_mgr.add_article(art)
                summary_text = self.summarizer.summarize(query=clean_query, articles=[art])
                return ResearchReport(
                    query=clean_query,
                    topic=art.title or direct_url,
                    summary=summary_text,
                    articles=[art],
                    citations=citation_mgr.list_citations(),
                    sources=[direct_url],
                    confidence=0.9,
                )

        # 1. Search for candidate items
        search_results = self.search_engine.search(
            query=clean_query,
            max_results=max_sources * 2,
            force_refresh=force_refresh,
        )

        # If empty, try simplified topic query
        if not search_results and effective_topic != clean_query:
            search_results = self.search_engine.search(
                query=effective_topic,
                max_results=max_sources * 2,
                force_refresh=force_refresh,
            )

        if not search_results:
            return ResearchReport(
                query=clean_query,
                topic=effective_topic,
                summary="No search results could be retrieved for this query.",
                confidence=0.0,
                uncertainties=["Search providers returned no results."],
            )

        # 2. Rank candidate search results
        ranked_items = self.ranker.rank_search_results(clean_query, search_results)
        candidate_items = ranked_items[:max_sources]

        # 3. Retrieve actual web pages and extract content
        articles: list[ExtractedArticle] = []
        citation_mgr = CitationManager()

        for item in candidate_items:
            # Check article cache first
            cached_art = self.cache.get_article(item.url)
            if cached_art and not force_refresh:
                articles.append(cached_art)
                citation_mgr.add_article(cached_art)
                continue

            # Fetch via HTTP (use snippet fallback instead of popping open visible desktop browser)
            page = self.page_fetcher.fetch(item.url)

            if page.is_success:
                article = self.content_extractor.extract(page, url=item.url)
                if article.word_count >= 15:
                    self.cache.set_article(item.url, article)
                    articles.append(article)
                    citation_mgr.add_article(article)
                else:
                    # If page extraction yielded too little text, use search snippet as fallback
                    fallback_art = ExtractedArticle(
                        url=item.url,
                        title=item.title,
                        text=item.snippet,
                        word_count=len(item.snippet.split()),
                    )
                    articles.append(fallback_art)
                    citation_mgr.add_article(fallback_art)
            else:
                # Use search snippet as graceful fallback
                fallback_art = ExtractedArticle(
                    url=item.url,
                    title=item.title,
                    text=item.snippet,
                    word_count=len(item.snippet.split()),
                )
                articles.append(fallback_art)
                citation_mgr.add_article(fallback_art)

        # 4. Rank articles and verify sources
        ranked_articles = self.ranker.rank_articles(clean_query, articles)
        usable_articles = ranked_articles[:max_sources] if ranked_articles else articles[:max_sources]

        confidence, corroborations, uncertainties = self.verifier.verify_articles(usable_articles)

        # 5. Generate grounded summary
        summary = self.summarizer.summarize(clean_query, usable_articles)

        # 6. Build verified claims list
        verified_claims: list[VerifiedClaim] = []
        for art in usable_articles:
            status = self.verifier.assess_claim_status(art.text[:1000])
            claim_text = art.title or art.text[:120]
            verified_claims.append(
                VerifiedClaim(
                    claim=claim_text,
                    status=status,
                    supporting_sources=[art.url],
                    confidence=confidence,
                )
            )

        sources_list = [c.url for c in citation_mgr.citations]

        return ResearchReport(
            query=clean_query,
            topic=effective_topic,
            summary=summary,
            verified_claims=verified_claims,
            citations=citation_mgr.citations,
            sources=sources_list,
            confidence=confidence,
            uncertainties=uncertainties,
            is_time_sensitive=self.should_research(clean_query),
            raw_articles=usable_articles,
        )

