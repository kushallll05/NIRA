"""Source verification, trust assessment, and claim corroboration."""

from __future__ import annotations

import re
from typing import Sequence
from urllib.parse import urlparse

from web.models import ExtractedArticle, VerifiedClaim


class SourceVerifier:
    """Evaluates source trust, separates confirmed facts from allegations, and checks consensus."""

    # High-trust authoritative domains
    OFFICIAL_TLDS = (".gov", ".edu", ".mil")
    ESTABLISHED_DOMAINS = {
        "reuters.com",
        "apnews.com",
        "bloomberg.com",
        "bbc.com",
        "bbc.co.uk",
        "wsj.com",
        "nytimes.com",
        "ft.com",
        "nature.com",
        "sciencemag.org",
        "arxiv.org",
        "github.com",
        "wired.com",
        "theverge.com",
        "arstechnica.com",
        "techcrunch.com",
        "zdnet.com",
        "bleepingcomputer.com",
        "python.org",
        "microsoft.com",
        "nvidia.com",
        "apple.com",
        "google.com",
        "ibm.com",
    }

    ALLEGATION_INDICATORS = (
        r"\balleg(?:ed|edly|ations?)\b",
        r"\baccused\b",
        r"\baccuses\b",
        r"\blawsuit\b",
        r"\bsued\b",
        r"\bsuing\b",
        r"\bclaims?\b",
        r"\bclaimed\b",
        r"\bpurported(?:ly)?\b",
        r"\brumor(?:ed|s)?\b",
        r"\bunconfirmed\b",
        r"\bunder\s+investigation\b",
        r"\bprobe\b",
        r"\bprosecutors\s+say\b",
        r"\bindictment\b",
    )

    CONFIRMED_FACT_INDICATORS = (
        r"\bannounced\b",
        r"\breleased\b",
        r"\bpublished\b",
        r"\bofficially\s+confirmed\b",
        r"\bstatement\b",
        r"\bdocumentation\b",
        r"\bverdict\b",
        r"\bpleaded\s+guilty\b",
        r"\bsigned\b",
    )

    OPINION_INDICATORS = (
        r"\bopinion\b",
        r"\bcolumn\b",
        r"\beditorial\b",
        r"\bi\s+think\b",
        r"\bi\s+believe\b",
        r"\bperspective\b",
        r"\bcommentary\b",
    )

    def assess_source_reputation(self, url: str) -> tuple[float, str]:
        """Return a trust score between 0.0 and 1.0 and a reputation category."""
        domain = self._extract_domain(url)
        if not domain:
            return 0.3, "unknown"

        # Tier 1: Government, Academic, or primary tech giants / official docs
        if any(domain.endswith(tld) for tld in self.OFFICIAL_TLDS):
            return 0.95, "institutional"

        # Check established news and primary technology providers
        for est in self.ESTABLISHED_DOMAINS:
            if domain == est or domain.endswith("." + est):
                return 0.88, "established_press_or_vendor"

        # Tier 3: Known social / forum / aggregator
        if any(s in domain for s in ("reddit.com", "x.com", "twitter.com", "medium.com")):
            return 0.45, "social_or_blog"

        return 0.65, "general_web"

    def assess_claim_status(self, text: str) -> str:
        """Classify statement as 'alleged', 'confirmed', 'opinion', or 'unverified'."""
        lowered = text.lower()

        if any(re.search(pat, lowered) for pat in self.ALLEGATION_INDICATORS):
            return "alleged"

        if any(re.search(pat, lowered) for pat in self.OPINION_INDICATORS):
            return "opinion"

        if any(re.search(pat, lowered) for pat in self.CONFIRMED_FACT_INDICATORS):
            return "verified"

        return "unverified"

    def verify_articles(
        self,
        articles: Sequence[ExtractedArticle],
    ) -> tuple[float, list[str], list[str]]:
        """Compute aggregate confidence, corroborations, and potential conflicts."""
        if not articles:
            return 0.0, [], ["No articles retrieved to verify claims."]

        domain_scores: list[float] = []
        domains_seen: set[str] = set()
        allegations: list[str] = []
        confirmed: list[str] = []

        for art in articles:
            dom = self._extract_domain(art.url)
            score, _ = self.assess_source_reputation(art.url)
            domain_scores.append(score)
            if dom:
                domains_seen.add(dom)

            status = self.assess_claim_status(art.text[:2000])
            if status == "alleged":
                allegations.append(art.title or dom)
            elif status == "verified":
                confirmed.append(art.title or dom)

        # Multi-source diversity bonus: independent domains increase confidence
        diversity_factor = min(len(domains_seen) * 0.15, 0.3)
        avg_score = sum(domain_scores) / len(domain_scores) if domain_scores else 0.5
        aggregate_confidence = min(round(avg_score * 0.7 + diversity_factor, 2), 0.95)

        uncertainties: list[str] = []
        if len(domains_seen) <= 1:
            uncertainties.append("Only a single source was inspected; independent corroboration is limited.")

        if allegations:
            uncertainties.append(
                f"Source reporting mentions ongoing allegations or legal disputes ({', '.join(allegations[:2])})."
            )

        corroborations: list[str] = []
        if len(domains_seen) >= 2:
            corroborations.append(f"Corroborated across {len(domains_seen)} independent domains: {', '.join(sorted(domains_seen)[:3])}.")

        return aggregate_confidence, corroborations, uncertainties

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

