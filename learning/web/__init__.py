"""NIRA Web Learning subsystem."""

from learning.web.extractor import ExtractedContent, WebExtractor
from learning.web.knowledge_base import KnowledgeBase
from learning.web.learner import WebLearner
from learning.web.searcher import SearchResult, WebSearcher
from learning.web.verifier import FactVerifier, VerifiedFact

__all__ = [
    "ExtractedContent",
    "WebExtractor",
    "KnowledgeBase",
    "WebLearner",
    "SearchResult",
    "WebSearcher",
    "FactVerifier",
    "VerifiedFact",
]

