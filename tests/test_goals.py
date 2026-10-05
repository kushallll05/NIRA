from autonomy.goals import GoalManager


def test_goal_creation() -> None:
    manager = GoalManager()

    goal = manager.add_goal(
        title="Build Nira",
        description="Build the autonomous desktop agent.",
        priority=9,
    )

    assert goal.title == "Build Nira"
    assert goal.description == (
        "Build the autonomous desktop agent."
    )
    assert goal.priority == 9
    assert goal.status == "pending"
    assert goal.progress == 0.0


def test_goal_manager_detects_pending_work() -> None:
    manager = GoalManager()

    assert not manager.has_pending_work()

    manager.add_goal(
        title="Build Nira",
        priority=9,
    )

    assert manager.has_pending_work()


def test_completed_goal_is_no_longer_pending() -> None:
    manager = GoalManager()

    goal = manager.add_goal(
        title="Test goal",
        priority=5,
    )

    manager.complete_goal(
        goal.goal_id
    )

    assert goal.status == "completed"
    assert goal.progress == 1.0
    assert not manager.has_pending_work()


def test_goals_are_ordered_by_priority() -> None:
    manager = GoalManager()

    low_priority = manager.add_goal(
        title="Low priority",
        priority=2,
    )

    high_priority = manager.add_goal(
        title="High priority",
        priority=9,
    )

    pending = manager.list_pending_goals()

    assert pending[0].goal_id == high_priority.goal_id
    assert pending[1].goal_id == low_priority.goal_id