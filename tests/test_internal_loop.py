from autonomy.goals import GoalManager
from autonomy.internal_loop import NiraInternalLoop


def create_loop() -> NiraInternalLoop:
    goals = GoalManager()

    return NiraInternalLoop(
        goals=goals,
    )


def test_internal_loop_runs_cycle() -> None:
    loop = create_loop()

    result = loop.run_cycle()

    assert loop.cycle_count == 1

    assert result.observed
    assert result.state_updated
    assert not result.work_available
    assert not result.action_needed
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