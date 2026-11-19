"""Citation manager for formatting source references and grounded evidence links."""

from __future__ import annotations

from urllib.parse import urlparse

from web.models import Citation, ExtractedArticle, SearchResultItem


class CitationManager:
    """Manages unique citations and formats Markdown citation footers."""

    def __init__(self) -> None:
        self.citations: list[Citation] = []
        self._url_to_id: dict[str, int] = {}

    def add_source(
        self,
        url: str,
        title: str = "",
        snippet: str = "",
    ) -> Citation:
        """Add a source URL and return its Citation object."""
        clean_url = url.strip()
        if clean_url in self._url_to_id:
            cite_id = self._url_to_id[clean_url]
            return self.citations[cite_id - 1]

        cite_id = len(self.citations) + 1
        self._url_to_id[clean_url] = cite_id

        domain = self._extract_domain(clean_url)
        clean_title = title.strip() or domain or f"Source {cite_id}"

        citation = Citation(
            id=cite_id,
            title=clean_title,
            url=clean_url,
            snippet=snippet.strip()[:200],
            domain=domain,
        )
        self.citations.append(citation)
        return citation

    def add_article(self, article: ExtractedArticle) -> Citation:
        return self.add_source(
            url=article.url,
            title=article.title,
            snippet=article.text[:200],
        )

    def add_search_result(self, item: SearchResultItem) -> Citation:
        return self.add_source(
            url=item.url,
            title=item.title,
            snippet=item.snippet,
        )

    def format_citations_footer(self) -> str:
        """Format a clean markdown references block."""
        if not self.citations:
            return ""

        lines = ["\n\nSources:"]
        for c in self.citations:
            lines.append(f"[{c.id}] {c.title} — {c.url}")
        return "\n".join(lines)

    def get_citation_tag(self, url: str) -> str:
        """Return the '[N]' markdown marker for a URL."""
        if url in self._url_to_id:
            return f"[{self._url_to_id[url]}]"
        return ""

    @staticmethod
    def _extract_domain(url: str) -> str:
        try:
            parsed = urlparse(url)
            netloc = parsed.netloc.lower()
            if netloc.startswith("www."):
                netloc = netloc[4:]
            return netloc
        except Exception:
            return ""

