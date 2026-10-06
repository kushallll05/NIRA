import pytest

from autonomy.action_builder import ActionBuilder
from autonomy.planning import PlanStep


def test_action_builder_creates_action() -> None:
    step = PlanStep(
        description="Open the browser",
    )

    builder = ActionBuilder()

    action = builder.build(step)

    assert action is step.action
    assert action.description == "Open the browser"
    assert action.tool_name == "unresolved"
    assert action.status == "pending"


def test_action_builder_rejects_empty_step() -> None:
    step = PlanStep(
        description="   ",
    )

    builder = ActionBuilder()

    with pytest.raises(ValueError):
        builder.build(step)


def test_plan_step_status_changes() -> None:
    step = PlanStep(
        description="Open the browser",
    )

    assert step.status == "pending"

    step.mark_running()

    assert step.status == "running"

    step.mark_completed()

    assert step.status == "completed"


def test_plan_step_can_mark_failed() -> None:
    step = PlanStep(
        description="Open the browser",
    )

    step.mark_running()
    step.mark_failed()

    assert step.status == "failed"