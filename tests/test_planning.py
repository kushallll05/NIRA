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


def test_planning_engine_prunes_redundant_followup_steps() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Open YouTube", '
            '"Select \'YouTube\' in browser navigation", '
            '"Click on YouTube app icon"'
            ']}'
        )
    )

    planner = PlanningEngine(model=model)
    manager = GoalManager()
    goal = manager.add_goal(
        title="Open YouTube",
        description="open YouTube",
        priority=7,
    )

    plan = planner.create_plan(goal)

    assert len(plan.steps) == 1
    assert plan.steps[0].description == "Open YouTube"


def test_planning_engine_prunes_profile_navigation_for_open_instagram() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Open Instagram", '
            '"Navigate to profile"'
            ']}'
        )
    )

    planner = PlanningEngine(model=model)
    manager = GoalManager()
    goal = manager.add_goal(
        title="Open instagram",
        description="open instagram",
        priority=7,
    )

    plan = planner.create_plan(goal)

    assert len(plan.steps) == 1
    assert plan.steps[0].description == "Open Instagram"


def test_planning_engine_creates_direct_youtube_search_plan() -> None:
    model = FakePlanningModel(
        response=(
            '{"steps": ['
            '"Open YouTube", '
            '"Search for python"'
            ']}'
        )
    )

    planner = PlanningEngine(model=model)
    manager = GoalManager()
    goal = manager.add_goal(
        title="Open youtube and search python",
        description="open youtube and search python",
        priority=7,
    )

    plan = planner.create_plan(goal)

    assert len(plan.steps) == 1
    assert plan.steps[0].description == "Search YouTube for python"


def test_planning_engine_creates_direct_youtube_search_plan_with_typo() -> None:
    model = FakePlanningModel(
        response='{"steps": ["Search find spiderman trailer in yotube"]}'
    )

    planner = PlanningEngine(model=model)
    manager = GoalManager()
    goal = manager.add_goal(
        title="Find spiderman trailer in yotube",
        description="find spiderman trailer in yotube",
        priority=7,
    )

    plan = planner.create_plan(goal)

    assert len(plan.steps) == 1
    assert plan.steps[0].description == "Search YouTube for spiderman trailer"


def test_planning_engine_open_youtube_for_me_does_not_search_for_me() -> None:
    model = FakePlanningModel(
        response='{"steps": ["Open YouTube"]}'
    )

    planner = PlanningEngine(model=model)
    manager = GoalManager()
    goal = manager.add_goal(
        title="Open youtube for me",
        description="open youtube for me",
        priority=7,
    )

    plan = planner.create_plan(goal)

    assert len(plan.steps) == 1
    assert "search" not in plan.steps[0].description.lower()
    assert "for me" not in plan.steps[0].description.lower()
    assert plan.steps[0].description == "Open YouTube"

