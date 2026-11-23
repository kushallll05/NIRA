from datetime import datetime, timedelta, timezone
import pytest

from autonomy.controller import AutonomyController, AutonomyLevel
from autonomy.goals import GoalManager
from autonomy.initiative.engine import InitiativeEngine
from autonomy.initiative.opportunity import (
    Opportunity,
    OpportunityDetector,
    OpportunityType,
)
from autonomy.initiative.scheduler import PriorityScheduler, ScheduledTask
from autonomy.initiative.suggester import ProactiveSuggester, Suggestion
from autonomy.internal_loop import NiraInternalLoop
from core.events.bus import EventBus


# --- 1. AutonomyController Tests ---

class TestAutonomyController:
    def test_default_autonomy_level(self):
        controller = AutonomyController()
        assert controller.level == AutonomyLevel.AUTONOMOUS

    def test_normalize_level_strings(self):
        controller = AutonomyController("manual")
        assert controller.level == AutonomyLevel.MANUAL

        controller = AutonomyController("assisted")
        assert controller.level == AutonomyLevel.ASSISTED

        controller = AutonomyController("FULL_INITIATIVE")
        assert controller.level == AutonomyLevel.FULL_INITIATIVE

    def test_invalid_level_raises(self):
        with pytest.raises(ValueError):
            AutonomyController("unrestricted_admin")

    def test_set_level_requires_authentication(self):
        controller = AutonomyController(AutonomyLevel.MANUAL)
        # Unauthenticated change fails
        assert not controller.set_level(AutonomyLevel.FULL_INITIATIVE, authenticated=False)
        assert controller.level == AutonomyLevel.MANUAL

        # Authenticated change succeeds
        assert controller.set_level(AutonomyLevel.FULL_INITIATIVE, authenticated=True)
        assert controller.level == AutonomyLevel.FULL_INITIATIVE

    def test_listeners_notified_on_change(self):
        controller = AutonomyController(AutonomyLevel.MANUAL)
        notifications = []
        controller.add_listener(lambda old, new: notifications.append((old, new)))

        controller.set_level(AutonomyLevel.ASSISTED)
        assert len(notifications) == 1
        assert notifications[0] == (AutonomyLevel.MANUAL, AutonomyLevel.ASSISTED)

    def test_initiative_permission_boundaries(self):
        manual = AutonomyController(AutonomyLevel.MANUAL)
        assert not manual.can_discover_opportunities()
        assert not manual.can_proactively_suggest()
        assert not manual.can_autonomously_execute("safe")

        assisted = AutonomyController(AutonomyLevel.ASSISTED)
        assert assisted.can_discover_opportunities()
        assert assisted.can_proactively_suggest()
        assert not assisted.can_autonomously_execute("safe")

        autonomous = AutonomyController(AutonomyLevel.AUTONOMOUS)
        assert autonomous.can_discover_opportunities()
        assert autonomous.can_proactively_suggest()
        assert autonomous.can_autonomously_execute("safe")
        assert autonomous.can_autonomously_execute("controlled")
        assert not autonomous.can_autonomously_execute("sensitive")
        assert not autonomous.can_autonomously_execute("critical")

        full = AutonomyController(AutonomyLevel.FULL_INITIATIVE)
        assert full.can_discover_opportunities()
        assert full.can_proactively_suggest()
        assert full.can_autonomously_execute("safe")
        assert full.can_autonomously_execute("controlled")
        assert not full.can_autonomously_execute("sensitive")


# --- 2. OpportunityDetector Tests ---

class TestOpportunityDetector:
    def test_detect_pending_goals(self):
        detector = OpportunityDetector()
        gm = GoalManager()
        gm.add_goal("Summarize meeting notes", "Process audio transcript", priority=8)

        ops = detector.detect_opportunities({"goals": gm})
        assert len(ops) >= 1
        assert ops[0].opportunity_type == OpportunityType.PENDING_GOAL
        assert "Summarize meeting notes" in ops[0].title
        assert ops[0].priority == 8

    def test_idle_cycle_detection(self):
        detector = OpportunityDetector(idle_cycle_threshold=5)
        # Not idle enough
        ops = detector.detect_opportunities({"idle_cycles": 3, "has_pending_work": False})
        assert len(ops) == 0

        # Idle threshold reached
        ops = detector.detect_opportunities({"idle_cycles": 6, "has_pending_work": False})
        assert len(ops) == 1
        assert ops[0].opportunity_type == OpportunityType.IDLE_ASSISTANCE

    def test_custom_detector_registration(self):
        detector = OpportunityDetector()

        def custom_check(ctx):
            if ctx.get("disk_full"):
                return [Opportunity(title="Low disk space alert", priority=9)]
            return []

        detector.register_detector(custom_check)
        ops = detector.detect_opportunities({"disk_full": True})
        assert any(op.title == "Low disk space alert" for op in ops)

    def test_opportunity_expiration(self):
        op = Opportunity(
            title="Short-lived opportunity",
            expires_at=datetime.now(timezone.utc) - timedelta(seconds=10),
        )
        assert op.is_expired()


# --- 3. PriorityScheduler Tests ---

class TestPriorityScheduler:
    def test_schedule_and_check_due(self):
        scheduler = PriorityScheduler()
        # Task due immediately
        t1 = scheduler.schedule("Health Ping", {"action": "check_health"}, priority=3)
        # Task due in future
        t2 = scheduler.schedule("Daily Report", {"action": "generate_report"}, delay_seconds=3600, priority=9)

        due = scheduler.get_due_tasks()
        assert len(due) == 1
        assert due[0].task_id == t1.task_id

    def test_recurring_task_rescheduling(self):
        scheduler = PriorityScheduler()
        t = scheduler.schedule(
            "Periodic Cache Sweep",
            {"action": "clean_cache"},
            interval_seconds=60.0,
            repeat=True,
        )

        due = scheduler.get_due_tasks()
        assert len(due) == 1
        scheduler.mark_executed(t.task_id)

        # Now status should still be scheduled, but scheduled_time pushed forward
        assert t.status == "scheduled"
        assert t.scheduled_time > datetime.now(timezone.utc)
        assert len(scheduler.get_due_tasks()) == 0

    def test_cancel_task(self):
        scheduler = PriorityScheduler()
        t = scheduler.schedule("Will be cancelled", {"action": "test"})
        assert scheduler.cancel(t.task_id)
        assert t.status == "cancelled"
        assert len(scheduler.get_due_tasks()) == 0


# --- 4. ProactiveSuggester Tests ---

class TestProactiveSuggester:
    def test_format_suggestion_for_pending_goal(self):
        suggester = ProactiveSuggester()
        op = Opportunity(
            title="Clean temp files",
            opportunity_type=OpportunityType.PENDING_GOAL,
        )
        sugg = suggester.format_suggestion(op)
        assert "Clean temp files" in sugg.prompt_text
        assert sugg.status == "pending"

    def test_accept_and_dismiss_suggestion(self):
        suggester = ProactiveSuggester()
        op = Opportunity(title="Suggest workout", opportunity_type=OpportunityType.IDLE_ASSISTANCE)
        sugg = suggester.format_suggestion(op)

        # Accept
        accepted = suggester.accept_suggestion(sugg.suggestion_id)
        assert accepted is not None
        assert accepted.status == "accepted"

        # Dismiss another
        op2 = Opportunity(title="Another suggestion")
        sugg2 = suggester.format_suggestion(op2)
        assert suggester.dismiss_suggestion(sugg2.suggestion_id)
        assert sugg2.status == "dismissed"


# --- 5. InitiativeEngine Integration Tests ---

class TestInitiativeEngineIntegration:
    def test_manual_mode_suppresses_initiative(self):
        controller = AutonomyController(AutonomyLevel.MANUAL)
        engine = InitiativeEngine(controller=controller)
        gm = GoalManager()
        gm.add_goal("Test Goal", priority=5)

        result = engine.evaluate_initiative({"goals": gm}, goal_manager=gm)
        assert result.opportunities_detected == 0
        assert result.suggestions_created == 0
        assert result.goals_spawned == 0

    def test_assisted_mode_creates_suggestions_only(self):
        events = EventBus()
        event_log = []
        events.subscribe("autonomy.suggestion_created", lambda e: event_log.append(e))

        controller = AutonomyController(AutonomyLevel.ASSISTED)
        engine = InitiativeEngine(controller=controller, events=events)
        gm = GoalManager()
        gm.add_goal("Draft response", priority=6)

        result = engine.evaluate_initiative({"goals": gm}, goal_manager=gm)
        assert result.opportunities_detected >= 1
        assert result.suggestions_created >= 1
        assert result.goals_spawned == 0
        assert any(e.name == "autonomy.suggestion_created" for e in event_log)

    def test_due_scheduled_task_spawns_goal_in_autonomous_mode(self):
        controller = AutonomyController(AutonomyLevel.AUTONOMOUS)
        engine = InitiativeEngine(controller=controller)
        gm = GoalManager()

        # Schedule a due task
        engine.schedule_task("System Integrity Check", {"description": "Verify system files"}, priority=8)

        result = engine.evaluate_initiative({"goals": gm}, goal_manager=gm)
        assert result.tasks_scheduled == 1
        assert result.goals_spawned == 1
        assert gm.has_pending_work()
        pending = gm.list_pending_goals()
        assert any("System Integrity Check" in g.title for g in pending)


# --- 6. NiraInternalLoop Initiative Integration Tests ---

class TestInternalLoopInitiative:
    def test_loop_evaluates_initiative_when_idle(self):
        events = EventBus()
        controller = AutonomyController(AutonomyLevel.AUTONOMOUS)
        engine = InitiativeEngine(controller=controller, events=events)

        gm = GoalManager()
        loop = NiraInternalLoop(
            goals=gm,
            initiative_engine=engine,
            events=events,
        )

        # First cycle with no goals: idle_cycles increments
        res = loop.run_cycle()
        assert res.observed
        assert not res.work_available

        # Schedule a task in the engine
        engine.schedule_task("Auto Backup", {"description": "Backup config files"}, priority=9)

        # Next cycle: initiative engine discovers due task and spawns a goal!
        res2 = loop.run_cycle()
        assert res2.work_available
        assert gm.has_pending_work()


# --- 7. NiraCore Initiative API Tests ---

def test_nira_core_initiative_api():
    from core.nira import NiraCore

    nira = NiraCore()
    assert nira.get_autonomy_level() == "autonomous"

    # Set to assisted
    assert nira.set_autonomy_level("assisted")
    assert nira.get_autonomy_level() == "assisted"

    # Schedule task through NiraCore
    task = nira.schedule_task("Test Scheduled Goal", {"description": "Test details"}, priority=7)
    assert task is not None
    assert task.title == "Test Scheduled Goal"
