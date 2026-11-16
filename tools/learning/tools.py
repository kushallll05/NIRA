"""Web learning and knowledge research tools for NIRA."""

from __future__ import annotations

from typing import Any

from learning.web.knowledge_base import KnowledgeBase
from learning.web.learner import WebLearner
from tools.base import Tool
from tools.result import ToolResult


class WebResearchTool(Tool):
    """Research an unknown topic or current fact online and store in knowledge base."""

    name = "learning.web_research"
    description = (
        "Research a topic or fact on the web, cross-verify sources, detect "
        "contradictions, and store verified knowledge for future retrieval."
    )
    risk_level = "controlled"

    argument_schema = {
        "topic": "string",
    }
    optional_arguments = {"query", "force_refresh"}

    def __init__(self, learner: WebLearner) -> None:
        self.learner = learner

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        topic = arguments.get("topic")
        query = arguments.get("query")
        force_refresh = bool(arguments.get("force_refresh", False))

        if not topic or not isinstance(topic, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'topic' must be a non-empty string.",
            )

        try:
            fact = self.learner.learn(
                topic=topic.strip(),
                query=query.strip() if isinstance(query, str) else None,
                force_refresh=force_refresh,
            )

            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Research completed on '{topic}'. Confidence: {fact.confidence:.2f}",
                data=fact.to_dict(),
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Web research failed for '{topic}': {error}",
            )


class QueryKnowledgeTool(Tool):
    """Query verified facts from NIRA's local knowledge base."""

    name = "learning.query_knowledge"
    description = "Search NIRA's persistent knowledge base for previously learned facts, sources, and confidence."
    risk_level = "safe"

    argument_schema = {
        "topic": "string",
    }
    optional_arguments = {"include_expired"}

    def __init__(self, knowledge_base: KnowledgeBase) -> None:
        self.knowledge_base = knowledge_base

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        topic = arguments.get("topic")
        include_expired = bool(arguments.get("include_expired", False))

        if not topic or not isinstance(topic, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'topic' must be a non-empty string.",
            )

        try:
            facts = self.knowledge_base.query(
                topic=topic.strip(),
                include_expired=include_expired,
            )

            if not facts:
                return ToolResult(
                    success=True,
                    tool_name=self.name,
                    message=f"No learned facts found for '{topic}'.",
                    data={"facts": [], "count": 0},
                    verified=True,
                )

            facts_data = [f.to_dict() for f in facts]
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Found {len(facts)} learned fact(s) for '{topic}'.",
                data={"facts": facts_data, "count": len(facts)},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to query knowledge base for '{topic}': {error}",
            )


class RecheckKnowledgeTool(Tool):
    """Recheck time-sensitive learned facts online to maintain freshness."""

    name = "learning.recheck_knowledge"
    description = "Recheck online whether a time-sensitive fact has changed and update knowledge freshness."
    risk_level = "controlled"

    argument_schema = {
        "topic": "string",
    }
    optional_arguments = set()

    def __init__(self, learner: WebLearner) -> None:
        self.learner = learner

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        topic = arguments.get("topic")
        if not topic or not isinstance(topic, str):
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'topic' must be a non-empty string.",
            )

        try:
            fact = self.learner.learn(topic=topic.strip(), force_refresh=True)
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Rechecked and updated knowledge for '{topic}'. Confidence: {fact.confidence:.2f}",
                data=fact.to_dict(),
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to recheck knowledge for '{topic}': {error}",
            )

