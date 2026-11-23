from pathlib import Path
import pytest

from learning.demonstration.extractor import WorkflowExtractor
from learning.demonstration.models import ActionRecord, Workflow, WorkflowStep
from learning.demonstration.recorder import DemonstrationRecorder
from learning.demonstration.runner import WorkflowRunner
from learning.demonstration.storage import WorkflowStore
from tools.base import Tool
from tools.executor import ToolExecutor
from tools.learning.tools import (
    ListWorkflowsTool,
    RecordDemonstrationTool,
    RunWorkflowTool,
)
from tools.registry import ToolRegistry
from tools.result import ToolResult


class DummyEchoTool(Tool):
    name = "dummy.echo"
    description = "Echo tool"
    risk_level = "safe"
    argument_schema = {"text": "string"}

    def execute(self, arguments):
        text = arguments.get("text", "")
        if text == "fail":
            return ToolResult(success=False, tool_name=self.name, error="Simulated failure")
        return ToolResult(success=True, tool_name=self.name, data={"output": text}, verified=True)


# --- 1. Demonstration Recorder Tests ---

class TestDemonstrationRecorder:
    def test_recorder_lifecycle(self):
        recorder = DemonstrationRecorder()
        assert not recorder.is_recording

        assert recorder.start_recording("Test Flow")
        assert recorder.is_recording
        assert recorder.current_session_name == "Test Flow"

        # Cannot double-start
        assert not recorder.start_recording("Second")

        # Record actions
        a1 = recorder.record_action("launch_app", target="Notepad")
        assert a1 is not None
        assert a1.action_type == "launch_app"
        assert a1.target == "Notepad"

        a2 = recorder.record_action("type", value="Hello World")
        assert a2.value == "Hello World"

        # Stop recording
        actions = recorder.stop_recording()
        assert not recorder.is_recording
        assert len(actions) == 2
        assert actions[0].target == "Notepad"
        assert actions[1].value == "Hello World"

    def test_record_action_while_inactive_is_noop(self):
        recorder = DemonstrationRecorder()
        act = recorder.record_action("click", target="button")
        assert act is None
        assert len(recorder.stop_recording()) == 0


# --- 2. Workflow Extractor Tests ---

class TestWorkflowExtractor:
    def test_extract_workflow_from_actions(self):
        extractor = WorkflowExtractor()
        actions = [
            ActionRecord(action_type="launch_app", target="Notepad"),
            ActionRecord(action_type="type", value="Important Meeting Notes"),
            ActionRecord(action_type="hotkey", value=["ctrl", "s"]),
        ]

        wf = extractor.extract_workflow(
            actions=actions,
            title="Create Meeting Notes",
            description="Opens notepad and types notes",
            trigger_phrases=["meeting notes", "create notes"],
        )

        assert wf.title == "Create Meeting Notes"
        assert len(wf.steps) == 3
        assert wf.steps[0].tool_name == "desktop.launch_app"
        assert wf.steps[0].tool_arguments == {"app_name": "Notepad"}
        assert wf.steps[1].tool_name == "desktop.type_text"
        assert wf.steps[1].tool_arguments == {"text": "Important Meeting Notes"}
        assert wf.steps[2].tool_name == "desktop.press_hotkey"
        assert wf.steps[2].tool_arguments == {"keys": ["ctrl", "s"]}

    def test_extractor_deduplicates_rapid_identical_clicks(self):
        extractor = WorkflowExtractor()
        actions = [
            ActionRecord(action_type="click", target="submit_button"),
            ActionRecord(action_type="click", target="submit_button"),  # rapid double click
            ActionRecord(action_type="type", value="Done"),
        ]

        wf = extractor.extract_workflow(actions=actions, title="Submit Form")
        assert len(wf.steps) == 2


# --- 3. Workflow Store Tests ---

class TestWorkflowStore:
    def test_save_get_find_delete_workflow(self, tmp_path):
        store_file = tmp_path / "workflows.json"
        store = WorkflowStore(storage_path=store_file)

        wf = Workflow(
            title="Search YouTube",
            description="Searches YouTube for videos",
            trigger_phrases=["search youtube", "open yt"],
            steps=[
                WorkflowStep(step_index=1, description="Open URL", tool_name="browser.open", tool_arguments={"url": "https://youtube.com"}),
            ],
        )

        store.save_workflow(wf)
        assert len(store.list_workflows()) == 1

        # Retrieve by ID
        loaded = store.get_workflow(wf.workflow_id)
        assert loaded is not None
        assert loaded.title == "Search YouTube"

        # Find by trigger
        found = store.find_by_trigger("search youtube")
        assert found is not None
        assert found.workflow_id == wf.workflow_id

        # Delete
        assert store.delete_workflow(wf.workflow_id)
        assert store.get_workflow(wf.workflow_id) is None


# --- 4. Workflow Runner Tests ---

class TestWorkflowRunner:
    def test_run_workflow_with_parameter_adaptation(self, tmp_path):
        registry = ToolRegistry()
        echo = DummyEchoTool()
        registry.register(echo)
        executor = ToolExecutor(registry=registry)

        store = WorkflowStore(storage_path=tmp_path / "wf.json")
        runner = WorkflowRunner(tool_executor=executor, store=store)

        wf = Workflow(
            title="Echo Workflow",
            steps=[
                WorkflowStep(step_index=1, description="Step 1", tool_name="dummy.echo", tool_arguments={"text": "Hello {name}"}),
                WorkflowStep(step_index=2, description="Step 2", tool_name="dummy.echo", tool_arguments={"text": "Status: {status}"}),
            ],
        )
        store.save_workflow(wf)

        res = runner.run_workflow(wf, parameters={"name": "Alice", "status": "active"})
        assert res.success
        assert res.completed_steps == 2
        assert wf.run_count == 1
        assert wf.success_count == 1
        assert wf.success_rate == 1.0

    def test_run_workflow_handles_step_failure(self, tmp_path):
        registry = ToolRegistry()
        echo = DummyEchoTool()
        registry.register(echo)
        executor = ToolExecutor(registry=registry)

        store = WorkflowStore(storage_path=tmp_path / "wf.json")
        runner = WorkflowRunner(tool_executor=executor, store=store)

        wf = Workflow(
            title="Failing Workflow",
            steps=[
                WorkflowStep(step_index=1, description="Step 1", tool_name="dummy.echo", tool_arguments={"text": "ok"}),
                WorkflowStep(step_index=2, description="Step 2", tool_name="dummy.echo", tool_arguments={"text": "fail"}),
            ],
        )
        store.save_workflow(wf)

        res = runner.run_workflow(wf)
        assert not res.success
        assert res.completed_steps == 1
        assert res.failed_step_index == 2
        assert wf.run_count == 1
        assert wf.success_count == 0
        assert wf.success_rate == 0.0


# --- 5. Demonstration Tools Integration Tests ---

class TestDemonstrationTools:
    def test_record_tool_start_and_stop(self):
        recorder = DemonstrationRecorder()
        tool = RecordDemonstrationTool(recorder=recorder)

        # Start
        res = tool.execute({"action": "start", "session_name": "Demo 1"})
        assert res.success
        assert recorder.is_recording

        recorder.record_action("click", target="icon")

        # Stop
        res2 = tool.execute({"action": "stop"})
        assert res2.success
        assert not recorder.is_recording
        assert res2.data["actions_count"] == 1

    def test_list_and_run_workflow_tools(self, tmp_path):
        registry = ToolRegistry()
        echo = DummyEchoTool()
        registry.register(echo)
        executor = ToolExecutor(registry=registry)

        store = WorkflowStore(storage_path=tmp_path / "wf.json")
        runner = WorkflowRunner(tool_executor=executor, store=store)

        wf = Workflow(
            title="Greet",
            steps=[
                WorkflowStep(step_index=1, description="Step 1", tool_name="dummy.echo", tool_arguments={"text": "Hi {user}"}),
            ],
        )
        store.save_workflow(wf)

        list_tool = ListWorkflowsTool(store=store)
        run_tool = RunWorkflowTool(runner=runner, store=store)

        # List
        l_res = list_tool.execute({})
        assert l_res.success
        assert l_res.data["count"] == 1

        # Run
        r_res = run_tool.execute({"workflow": "Greet", "parameters": {"user": "Bob"}})
        assert r_res.success
        assert r_res.data["completed_steps"] == 1

