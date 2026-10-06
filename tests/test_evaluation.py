from autonomy.evaluation import EvaluationEngine
from autonomy.plan_executor import PlanExecutionResult


def test_evaluation_accepts_successful_plan() -> None:
    evaluator = EvaluationEngine()

    execution_result = PlanExecutionResult(
        success=True,
        completed_steps=3,
    )

    result = evaluator.evaluate(
        execution_result,
    )

    assert result.success
    assert result.goal_progress == 1.0
    assert not result.needs_retry
    assert not result.needs_replan
    assert "completed successfully" in result.reason


def test_evaluation_detects_partial_failure() -> None:
    evaluator = EvaluationEngine()

    execution_result = PlanExecutionResult(
        success=False,
        completed_steps=2,
        errors=["Step failed."],
    )

    result = evaluator.evaluate(
        execution_result,
    )

    assert not result.success
    assert result.goal_progress == 0.0
    assert result.needs_retry
    assert result.needs_replan
    assert "partial progress" in result.reason


def test_evaluation_detects_failure_before_progress() -> None:
    evaluator = EvaluationEngine()

    execution_result = PlanExecutionResult(
        success=False,
        completed_steps=0,
        errors=["Unable to resolve action."],
    )

    result = evaluator.evaluate(
        execution_result,
    )

    assert not result.success
    assert result.goal_progress == 0.0
    assert result.needs_retry
    assert not result.needs_replan
    assert "before any step" in result.reason