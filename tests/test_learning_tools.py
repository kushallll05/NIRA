"""Unit tests for NIRA Learning tools."""

from pathlib import Path
import pytest

from learning.web.knowledge_base import KnowledgeBase
from learning.web.learner import WebLearner
from learning.web.searcher import SearchResult, WebSearcher
from tools.learning.tools import (
    QueryKnowledgeTool,
    RecheckKnowledgeTool,
    WebResearchTool,
)


class MockSearcher(WebSearcher):
    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        return [
            SearchResult(
                title="Artemis Program Update",
                url="https://nasa.gov/artemis",
                snippet="NASA's Artemis program plans to land astronauts on the Moon.",
            ),
        ]


class TestLearningTools:
    def test_web_research_tool_execution(self, tmp_path: Path):
        kb = KnowledgeBase(database_path=tmp_path / "tools_kb.db")
        learner = WebLearner(searcher=MockSearcher(), knowledge_base=kb)
        tool = WebResearchTool(learner=learner)

        # Missing argument
        res_fail = tool.execute({})
        assert not res_fail.success
        assert "Argument 'topic'" in res_fail.error

        # Successful research
        res = tool.execute({"topic": "Artemis Program"})
        assert res.success
        assert res.data["topic"] == "Artemis Program"
        assert "Artemis" in res.data["summary"]
        assert len(res.data["sources"]) == 1

    def test_query_knowledge_tool(self, tmp_path: Path):
        kb = KnowledgeBase(database_path=tmp_path / "tools_kb.db")
        learner = WebLearner(searcher=MockSearcher(), knowledge_base=kb)
        # Seed knowledge
        learner.learn("Moon Exploration")

        query_tool = QueryKnowledgeTool(knowledge_base=kb)

        # Query known fact
        res = query_tool.execute({"topic": "Moon"})
        assert res.success
        assert res.data["count"] >= 1

        # Query unknown fact
        res_empty = query_tool.execute({"topic": "Mars Colonies"})
        assert res_empty.success
        assert res_empty.data["count"] == 0

    def test_recheck_knowledge_tool(self, tmp_path: Path):
        kb = KnowledgeBase(database_path=tmp_path / "tools_kb.db")
        learner = WebLearner(searcher=MockSearcher(), knowledge_base=kb)
        recheck_tool = RecheckKnowledgeTool(learner=learner)

        res = recheck_tool.execute({"topic": "Artemis Mission"})
        assert res.success
        assert res.data["topic"] == "Artemis Mission"
        assert res.data["confidence"] > 0.0

