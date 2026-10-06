from autonomy.goals import GoalManager
from autonomy.internal_loop import NiraInternalLoop
from autonomy.planning import PlanningEngine
from cognition.model import LanguageModel


class FakePlanningModel(LanguageModel):
    """Deterministic model for internal-loop tests."""

    def __init__(self, response: str) -> None:
        self.response = response
        self.call_count = 0

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        self.call_count += 1
        return self.response


def create_loop(
    planner: PlanningEngine | None = None,
) -> NiraInternalLoop:
    goals = GoalManager()

    return NiraInternalLoop(
        goals=goals,
        planner=planner,
    )


def test_internal_loop_runs_cycle() -> None:
    loop = create_loop()

    result = loop.run_cycle()

    assert loop.cycle_count == 1

    assert result.observed
    assert result.state_updated
    assert not result.work_available
    assert not result.action_needed
    assert not result.plan_created
    assert result.plan is None
    assert result.timestamp is not None


def test_internal_loop_counts_cycles() -> None:
    loop = create_loop()

    loop.run_cycle()
    loop.run_cycle()
    loop.run_cycle()

    assert loop.cycle_count == 3


def test_internal_loop_detects_pending_goal() -> None:
    loop = create_loop()

    loop.goals.add_goal(
        title="Finish Nira memory system",
        priority=8,
    )

    result = loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert not result.plan_created
    assert result.plan is None


def test_internal_loop_creates_plan_for_pending_goal() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Design the feature", '
            '"Implement the feature", '
            '"Test the feature"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    loop = create_loop(
        planner=planner,
    )

    goal = loop.goals.add_goal(
        title="Build Nira feature",
        priority=9,
    )

    result = loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert result.plan_created

    assert result.plan is not None
    assert result.plan.goal_id == goal.goal_id

    assert goal.active_plan is result.plan
    assert len(result.plan.steps) == 3

    assert model.call_count == 1


def test_internal_loop_reuses_existing_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"First step", '
            '"Second step"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    loop = create_loop(
        planner=planner,
    )

    goal = loop.goals.add_goal(
        title="Continue Nira",
        priority=9,
    )

    first_result = loop.run_cycle()

    assert first_result.plan_created
    assert first_result.plan is not None

    second_result = loop.run_cycle()

    assert not second_result.plan_created
    assert second_result.plan is first_result.plan

    assert goal.active_plan is first_result.plan
    assert model.call_count == 1