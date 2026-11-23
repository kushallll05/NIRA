from pathlib import Path
import pytest

from learning.experience.journal import ExperienceJournal
from learning.experience.models import ExperienceEntry, ExperienceOutcome
from learning.experience.reflector import ExperienceReflector
from tools.learning.tools import QueryExperienceTool


# --- 1. ExperienceJournal Tests ---

class TestExperienceJournal:
    def test_record_and_retrieve_entries(self, tmp_path):
        journal_file = tmp_path / "journal.json"
        journal = ExperienceJournal(storage_path=journal_file)

        e1 = ExperienceEntry(
            goal_id="g1",
            title="Download Python installer",
            outcome=ExperienceOutcome.SUCCESS,
            successful_tools=["browser.open", "browser.click"],
            failed_tools=[],
        )
        e2 = ExperienceEntry(
            goal_id="g2",
            title="Download Python installer",
            outcome=ExperienceOutcome.FAILURE,
            successful_tools=["browser.open"],
            failed_tools=["browser.click"],
            error_message="Button not found",
        )

        journal.record_entry(e1)
        journal.record_entry(e2)

        # Retrieve
        entries = journal.list_entries()
        assert len(entries) == 2

        # Tool reliability
        rel_click = journal.get_tool_reliability("browser.click")
        assert rel_click["total_uses"] == 2
        assert rel_click["successes"] == 1
        assert rel_click["failures"] == 1
        assert rel_click["success_rate"] == 0.5

        rel_open = journal.get_tool_reliability("browser.open")
        assert rel_open["total_uses"] == 2
        assert rel_open["successes"] == 2
        assert rel_open["success_rate"] == 1.0

    def test_bounded_storage_limit(self, tmp_path):
        journal_file = tmp_path / "journal.json"
        journal = ExperienceJournal(storage_path=journal_file, max_entries=3)

        for i in range(5):
            journal.record_entry(ExperienceEntry(goal_id=f"g{i}", title=f"Task {i}", outcome=ExperienceOutcome.SUCCESS))

        entries = journal.list_entries(limit=10)
        assert len(entries) == 3


# --- 2. ExperienceReflector Tests ---

class TestExperienceReflector:
    def test_reflector_derives_insights_for_goal(self, tmp_path):
        journal_file = tmp_path / "journal.json"
        journal = ExperienceJournal(storage_path=journal_file)

        journal.record_entry(
            ExperienceEntry(
                goal_id="g1",
                title="Search recent tech news",
                outcome=ExperienceOutcome.SUCCESS,
                successful_tools=["web.search", "web.extract_content"],
            )
        )
        journal.record_entry(
            ExperienceEntry(
                goal_id="g2",
                title="Search recent tech news",
                outcome=ExperienceOutcome.FAILURE,
                failed_tools=["legacy.search"],
                error_message="Endpoint blocked",
            )
        )

        reflector = ExperienceReflector(journal=journal)
        reflection = reflector.reflect_on_goal("Search recent tech news")

        assert reflection["has_past_experience"]
        assert "web.search" in reflection["recommended_tools"]
        assert "legacy.search" in reflection["tools_to_avoid"]
        assert reflection["past_failures_detected"]

    def test_reflector_health_summary(self, tmp_path):
        journal_file = tmp_path / "journal.json"
        journal = ExperienceJournal(storage_path=journal_file)

        journal.record_entry(
            ExperienceEntry(
                goal_id="g1",
                title="Task 1",
                outcome=ExperienceOutcome.FAILURE,
                failed_tools=["flaky.tool"],
            )
        )

        reflector = ExperienceReflector(journal=journal)
        health = reflector.summarize_system_health()
        assert health["total_recorded"] == 1
        assert health["overall_success_rate"] == 0.0
        assert any(t["tool"] == "flaky.tool" for t in health["troublesome_tools"])


# --- 3. QueryExperienceTool Tests ---

class TestQueryExperienceTool:
    def test_query_tool_execution(self, tmp_path):
        journal_file = tmp_path / "journal.json"
        journal = ExperienceJournal(storage_path=journal_file)
        journal.record_entry(
            ExperienceEntry(
                goal_id="g1",
                title="Compile Rust project",
                outcome=ExperienceOutcome.SUCCESS,
                successful_tools=["desktop.launch_app"],
            )
        )

        reflector = ExperienceReflector(journal=journal)
        tool = QueryExperienceTool(reflector=reflector)

        res = tool.execute({"query": "Compile Rust"})
        assert res.success
        assert res.data["has_past_experience"]
        assert "desktop.launch_app" in res.data["recommended_tools"]


# --- 4. NiraCore Integration Tests ---

def test_nira_core_demonstration_and_experience_api():
    from core.nira import NiraCore

    nira = NiraCore()

    # Demonstration recording
    assert nira.start_demonstration_recording("Open Notepad and write")
    nira.record_demonstration_action("launch_app", target="Notepad")
    nira.record_demonstration_action("type", value="Sample text")

    wf = nira.stop_demonstration_and_save(
        title="Open Notepad and write",
        description="Quick test flow",
        trigger_phrases=["open notepad"],
    )

    assert wf is not None
    assert wf.title == "Open Notepad and write"
    assert len(wf.steps) == 2

    workflows = nira.list_workflows()
    assert len(workflows) >= 1

    # Experience reflection
    exp = nira.query_experience("Unknown Goal")
    assert not exp["has_past_experience"]

