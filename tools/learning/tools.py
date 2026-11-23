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


# --- Demonstration Learning & Experience Tools (Phase 11B) ---

class RecordDemonstrationTool(Tool):
    """Start or stop recording user demonstrations for workflow extraction."""

    name = "learning.record_demonstration"
    description = "Start or stop recording a user demonstration session to learn reusable workflows."
    risk_level = "safe"

    argument_schema = {
        "action": "string",  # 'start' or 'stop'
    }
    optional_arguments = {"session_name"}

    def __init__(self, recorder: Any) -> None:
        self.recorder = recorder

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        action = str(arguments.get("action", "")).strip().lower()
        session_name = arguments.get("session_name", "Demonstration Session")

        if action == "start":
            started = self.recorder.start_recording(session_name)
            if started:
                return ToolResult(
                    success=True,
                    tool_name=self.name,
                    message=f"Started recording demonstration: '{session_name}'.",
                    data={"recording": True, "session_name": session_name},
                )
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Demonstration recording is already active.",
            )

        elif action == "stop":
            actions = self.recorder.stop_recording()
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Stopped recording. Captured {len(actions)} action(s).",
                data={"actions_count": len(actions), "actions": [a.to_dict() for a in actions]},
            )

        return ToolResult(
            success=False,
            tool_name=self.name,
            error="Argument 'action' must be 'start' or 'stop'.",
        )


class ListWorkflowsTool(Tool):
    """List learned workflows saved in NIRA's workflow repository."""

    name = "learning.list_workflows"
    description = "List all reusable workflows learned from user demonstrations."
    risk_level = "safe"

    argument_schema = {}
    optional_arguments = set()

    def __init__(self, store: Any) -> None:
        self.store = store

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            workflows = self.store.list_workflows()
            data = [w.to_dict() for w in workflows]
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=f"Found {len(workflows)} learned workflow(s).",
                data={"workflows": data, "count": len(workflows)},
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to list workflows: {error}",
            )


class RunWorkflowTool(Tool):
    """Execute a learned workflow by name or ID with optional parameters."""

    name = "learning.run_workflow"
    description = "Run a previously learned workflow with parameter adaptation."
    risk_level = "controlled"

    argument_schema = {
        "workflow": "string",  # title or workflow_id
    }
    optional_arguments = {"parameters"}

    def __init__(self, runner: Any, store: Any) -> None:
        self.runner = runner
        self.store = store

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        identifier = str(arguments.get("workflow", "")).strip()
        params = arguments.get("parameters", {})

        wf = self.store.get_workflow(identifier) or self.store.find_by_title(identifier) or self.store.find_by_trigger(identifier)
        if wf is None:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Workflow '{identifier}' not found in library.",
            )

        try:
            res = self.runner.run_workflow(wf, parameters=params)
            return ToolResult(
                success=res.success,
                tool_name=self.name,
                message=(
                    f"Workflow '{wf.title}' executed successfully ({res.completed_steps}/{res.total_steps} steps)."
                    if res.success
                    else f"Workflow '{wf.title}' failed at step {res.failed_step_index}: {res.error}"
                ),
                data={
                    "workflow_id": wf.workflow_id,
                    "title": wf.title,
                    "completed_steps": res.completed_steps,
                    "total_steps": res.total_steps,
                    "success": res.success,
                },
                verified=res.success,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to execute workflow '{wf.title}': {error}",
            )


class QueryExperienceTool(Tool):
    """Query historical execution experience and tool reliability insights."""

    name = "learning.query_experience"
    description = "Check past execution results, tool reliability, and reflection notes for a task."
    risk_level = "safe"

    argument_schema = {
        "query": "string",
    }
    optional_arguments = set()

    def __init__(self, reflector: Any) -> None:
        self.reflector = reflector

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        query = str(arguments.get("query", "")).strip()
        if not query:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error="Argument 'query' must not be empty.",
            )

        try:
            reflection = self.reflector.reflect_on_goal(query)
            return ToolResult(
                success=True,
                tool_name=self.name,
                message=reflection.get("notes", "Experience retrieved."),
                data=reflection,
                verified=True,
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=f"Failed to query experience: {error}",
            )


