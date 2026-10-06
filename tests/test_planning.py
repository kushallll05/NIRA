from autonomy.goals import GoalManager
from autonomy.planning import PlanningEngine
from cognition.model import LanguageModel


class FakePlanningModel(LanguageModel):
    """
    Deterministic model used to test the planning engine.
    """

    def __init__(self, response: str) -> None:
        self.response = response

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        return self.response


def create_goal():
    manager = GoalManager()

    return manager.add_goal(
        title="Build Nira",
        description="Build the autonomous desktop AI agent.",
        priority=9,
    )


def test_planning_engine_creates_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Design the subsystem", '
            '"Implement the subsystem", '
            '"Test the subsystem"'
            ']}'
        )
    )

    planner = PlanningEngine(
        model=model,
    )

    goal = create_goal()

    plan = planner.create_plan(
        goal
    )

    assert plan.goal_id == goal.goal_id
    assert len(plan.steps) == 3

    assert (
        plan.steps[0].description
        == "Design the subsystem"
    )

    assert (
        plan.steps[1].description
        == "Implement the subsystem"
    )

    assert plan.status == "pending"


def test_plan_returns_current_step() -> None:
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

    goal = create_goal()

    plan = planner.create_plan(
        goal
    )

    current = plan.current_step

    assert current is not None
    assert current.description == "First step"


def test_planning_engine_rejects_invalid_json() -> None:
    model = FakePlanningModel(
        response="This is not JSON."
    )

    planner = PlanningEngine(
        model=model,
    )

    goal = create_goal()

    try:
        planner.create_plan(goal)
    except ValueError as error:
        assert "invalid JSON" in str(error)
    else:
        raise AssertionError(
            "Expected ValueError."
        )