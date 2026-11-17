"""Fact verifier for NIRA Web Learning.

Analyzes extracted web evidence across multiple sources, detects consensus
or contradiction, determines time-sensitivity, and assigns confidence scores.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import Any


@dataclass
class VerifiedFact:
    """Represents a cross-verified, synthesized fact from web sources."""

    topic: str
    summary: str
    confidence: float
    sources: list[str] = field(default_factory=list)
    is_time_sensitive: bool = False
    ttl_days: int = 30
    consensus: bool = True
    uncertainty_notes: str = ""
    verified_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "topic": self.topic,
            "summary": self.summary,
            "confidence": self.confidence,
            "sources": self.sources,
            "is_time_sensitive": self.is_time_sensitive,
            "ttl_days": self.ttl_days,
            "consensus": self.consensus,
            "uncertainty_notes": self.uncertainty_notes,
            "verified_at": self.verified_at,
        }


class FactVerifier:
    """Evaluates multi-source evidence and assigns confidence and freshness."""

    TIME_SENSITIVE_MARKERS = (
        r"\b(?:current|currently|latest|recent|recently|today|now)\b",
        r"\b(?:price|cost|stock|valuation|salary|worth)\b",
        r"\b(?:version|release|update|build|patch)\b",
        r"\b(?:president|prime minister|ceo|founder|leader|chancellor|governor)\b",
        r"\b(?:population|ranking|status|score|temperature|weather)\b",
        r"\b(?:202[4-9]|203[0-9])\b",
    )

    CONTRADICTION_PAIRS = (
        (r"\byes\b", r"\bno\b"),
        (r"\btrue\b", r"\bfalse\b"),
        (r"\bis alive\b", r"\bdied|passed away|deceased\b"),
        (r"\bsucceeded\b", r"\bfailed\b"),
        (r"\bincreased\b", r"\bdecreased|dropped\b"),
        (r"\bavailable\b", r"\bunavailable|discontinued\b"),
    )

    def __init__(
        self,
        default_stable_ttl_days: int = 365,
        default_ephemeral_ttl_days: int = 14,
    ) -> None:
        self.default_stable_ttl_days = default_stable_ttl_days
        self.default_ephemeral_ttl_days = default_ephemeral_ttl_days

    def is_time_sensitive(self, text: str) -> bool:
        """Check whether the topic or fact content indicates changing or ephemeral data."""
        lowered = text.lower()
        for pat in self.TIME_SENSITIVE_MARKERS:
            if re.search(pat, lowered):
                return True
        return False

    def detect_disagreement(self, texts: list[str]) -> tuple[bool, str]:
        """Inspect multiple text samples for obvious direct contradictions."""
        if len(texts) < 2:
            return False, ""

        lowered_texts = [t.lower() for t in texts]

        for pos_pat, neg_pat in self.CONTRADICTION_PAIRS:
            has_pos = any(re.search(pos_pat, t) for t in lowered_texts)
            has_neg = any(re.search(neg_pat, t) for t in lowered_texts)
            if has_pos and has_neg:
                return True, f"Conflict detected between patterns: '{pos_pat}' vs '{neg_pat}'"

        return False, ""

    def verify_and_synthesize(
        self,
        topic: str,
        evidence_items: list[dict[str, str]],
    ) -> VerifiedFact:
        """Synthesize multiple evidence items into a VerifiedFact."""
        if not evidence_items:
            return VerifiedFact(
                topic=topic,
                summary=f"No verified information found for '{topic}'.",
                confidence=0.0,
                sources=[],
                is_time_sensitive=False,
                ttl_days=self.default_stable_ttl_days,
                consensus=False,
                uncertainty_notes="Zero evidence items provided.",
            )

        sources = list(dict.fromkeys(
            item.get("url", "") for item in evidence_items if item.get("url")
        ))
        snippets = [
            item.get("snippet", "") or item.get("text", "")
            for item in evidence_items
        ]
        clean_snippets = [s.strip() for s in snippets if s.strip()]

        # Check for contradictions
        has_conflict, conflict_note = self.detect_disagreement(clean_snippets)

        # Check time sensitivity
        combined_text = f"{topic} " + " ".join(clean_snippets)
        time_sensitive = self.is_time_sensitive(combined_text)
        ttl = (
            self.default_ephemeral_ttl_days
            if time_sensitive
            else self.default_stable_ttl_days
        )

        # Calculate confidence based on multi-source confirmation
        unique_sources = len(sources)
        if has_conflict:
            confidence = 0.45
            uncertainty = conflict_note
            consensus = False
        elif unique_sources >= 3:
            confidence = 0.90
            uncertainty = ""
            consensus = True
        elif unique_sources == 2:
            confidence = 0.80
            uncertainty = ""
            consensus = True
        else:
            confidence = 0.65
            uncertainty = "Single-source observation; corroboration recommended."
            consensus = True

        # Synthesize summary: take best coherent evidence sentence
        summary = self._synthesize_summary(topic, clean_snippets)

        return VerifiedFact(
            topic=topic,
            summary=summary,
            confidence=confidence,
            sources=sources,
            is_time_sensitive=time_sensitive,
            ttl_days=ttl,
            consensus=consensus,
            uncertainty_notes=uncertainty,
        )

    @staticmethod
    def _synthesize_summary(topic: str, snippets: list[str]) -> str:
        """Pick or compose the most informative summary sentence."""
        if not snippets:
            return f"Information about {topic}."

        clean_snips = [re.sub(r"\s+", " ", s).strip() for s in snippets if s.strip()]
        if not clean_snips:
            return f"Information about {topic}."

        keywords = set(re.findall(r"\b\w{3,}\b", topic.lower()))
        matched_snips: list[str] = []

        for snip in clean_snips:
            words = set(re.findall(r"\b\w{3,}\b", snip.lower()))
            if (keywords & words or len(words) >= 5) and len(snip.split()) >= 4:
                # Avoid duplicate / overlapping snippet content
                if not any(snip in m or m in snip for m in matched_snips):
                    matched_snips.append(snip)
                    if len(matched_snips) >= 2:
                        break

        if matched_snips:
            return " ".join(matched_snips)

        return clean_snips[0]

