from autonomy.evaluation import EvaluationEngine
from autonomy.goals import GoalManager
from autonomy.plan_executor import PlanExecutionResult
from autonomy.planning import PlanningEngine
from autonomy.recovery import RecoveryEngine
from cognition.model import LanguageModel


class FakePlanningModel(LanguageModel):
    def __init__(self) -> None:
        self.call_count = 0

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        self.call_count += 1

        return (
            '{"steps": ['
            '"Try an alternative approach", '
            '"Verify the result"'
            ']}'
        )


def create_failed_evaluation():
    return EvaluationEngine().evaluate(
        execution_result=PlanExecutionResult(
            success=False,
            completed_steps=1,
            errors=["Step failed."],
        )
    )


def test_recovery_replans_after_failure() -> None:
    model = FakePlanningModel()
    planner = PlanningEngine(model=model)
    recovery = RecoveryEngine(planner=planner)

    goals = GoalManager()

    goal = goals.add_goal(
        title="Complete Nira task",
        priority=9,
    )

    evaluation = create_failed_evaluation()

    result = recovery.recover(
        goal=goal,
        evaluation=evaluation,
    )

    assert result.recovered
    assert result.action == "replan"
    assert result.new_plan is not None
    assert result.new_plan.goal_id == goal.goal_id
    assert goal.active_plan is result.new_plan
    assert model.call_count == 1


def test_recovery_stops_when_no_planner_exists() -> None:
    recovery = RecoveryEngine()

    goals = GoalManager()

    goal = goals.add_goal(
        title="Complete Nira task",
        priority=9,
    )

    evaluation = create_failed_evaluation()

    result = recovery.recover(
        goal=goal,
        evaluation=evaluation,
    )

    assert not result.recovered
    assert result.action == "stop"
    assert "No planning engine" in result.reason


def test_recovery_respects_replan_limit() -> None:
    model = FakePlanningModel()
    planner = PlanningEngine(model=model)

    recovery = RecoveryEngine(
        planner=planner,
        max_replans=2,
    )

    goals = GoalManager()

    goal = goals.add_goal(
        title="Complete Nira task",
        priority=9,
    )

    evaluation = create_failed_evaluation()

    first = recovery.recover(goal, evaluation)
    second = recovery.recover(goal, evaluation)
    third = recovery.recover(goal, evaluation)

    assert first.action == "replan"
    assert second.action == "replan"

    assert not third.recovered
    assert third.action == "stop"

    assert model.call_count == 2