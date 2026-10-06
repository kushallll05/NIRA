from core.nira import NiraCore
from cognition.model import LanguageModel


class FakeModel(LanguageModel):
    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        return (
            '{"steps": ['
            '"Understand the task", '
            '"Implement the solution", '
            '"Test the solution"'
            ']}'
        )


def test_nira_core_connects_planning_to_runtime() -> None:
    model = FakeModel()
    nira = NiraCore(model=model)

    goal = nira.runtime.goals.add_goal(
        title="Build Nira feature",
        priority=9,
    )

    result = nira.runtime.internal_loop.run_cycle()

    assert result.work_available
    assert result.action_needed
    assert result.plan_created
    assert result.plan is not None
    assert result.plan.goal_id == goal.goal_id
    assert goal.active_plan is result.plan
    assert len(result.plan.steps) == 3