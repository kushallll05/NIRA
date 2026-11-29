
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from autonomy.evaluation import EvaluationEngine, EvaluationResult
from autonomy.goals import GoalManager
from autonomy.plan_executor import PlanExecutionResult, PlanExecutor
from autonomy.planning import Plan, PlanningEngine
from autonomy.recovery import RecoveryEngine, RecoveryResult
from autonomy.observation import ObservationEngine, ObservationSnapshot
from autonomy.decision import DecisionEngine, DecisionResult

from core.events.bus import EventBus
from core.events.event import NiraEvent


@dataclass
class InternalCycleResult:
    observed: bool
    state_updated: bool
    work_available: bool
    action_needed: bool
    plan_created: bool
    plan: Plan | None
    execution_started: bool
    execution_result: PlanExecutionResult | None
    evaluation: EvaluationResult | None
    recovery_result: RecoveryResult | None
    timestamp: datetime
    initiative_result: Any = None


class NiraInternalLoop:
    def __init__(
        self,
        goals: GoalManager,
        planner: PlanningEngine | None = None,
        plan_executor: PlanExecutor | None = None,
        evaluation_engine: EvaluationEngine | None = None,
        recovery_engine: RecoveryEngine | None = None,
        observation_engine: ObservationEngine | None = None,
        decision_engine: DecisionEngine | None = None,
        initiative_engine: Any = None,
        experience_journal: Any = None,
        events: EventBus | None = None,
    ) -> None:
        self.goals = goals
        self.planner = planner
        self.plan_executor = plan_executor
        self.evaluation_engine = evaluation_engine
        self.recovery_engine = recovery_engine
        self.observation_engine = observation_engine or ObservationEngine()
        self.decision_engine = decision_engine or DecisionEngine()
        self.initiative_engine = initiative_engine
        self.experience_journal = experience_journal

        self.last_observation: ObservationSnapshot | None = None
        self.last_decision: DecisionResult | None = None
        self.last_action_feedback: dict | None = None
        self.last_initiative_result: Any = None
        self.idle_cycles: int = 0

        self.cycle_count = 0
        self.events = events
        self._current_executing_goal_id: str | None = None

    def run_cycle(self) -> InternalCycleResult:
        self.cycle_count += 1

        observed = self.observe()
        state_updated = self.update_internal_state()
        work_available = self.check_pending_work()
        action_needed = self.decide_action(work_available)

        plan_created = False
        plan: Plan | None = None

        if action_needed:
            plan, plan_created = self.ensure_plan()

        execution_started = False
        execution_result: PlanExecutionResult | None = None
        evaluation: EvaluationResult | None = None
        recovery_result: RecoveryResult | None = None

        if plan is not None and self.plan_executor is not None:
            execution_started = True
            execution_result = self.execute_plan(plan)

        if execution_result is not None and plan is not None:
            executed_goal_id = plan.goal_id

            self.last_action_feedback = {
                "success": execution_result.success,
                "goal_id": executed_goal_id,
                "plan_status": plan.status,
                "completed_steps": execution_result.completed_steps,
                "failed_step": (
                    execution_result.failed_step.description
                    if execution_result.failed_step is not None
                    else None
                ),
                "waiting_for_approval": (
                    execution_result.waiting_for_approval
                ),
                "result_data": (
                    execution_result.last_result.data
                    if execution_result.last_result is not None
                    else None
                ),
                "result_message": (
                    execution_result.last_result.message
                    if execution_result.last_result is not None
                    else None
                ),
            }

            # Approval is a paused state, not an execution failure.
            if execution_result.waiting_for_approval:
                if self.events is not None:
                    self.events.publish(
                        NiraEvent(
                            name="autonomy.execution_completed",
                            data=self.last_action_feedback.copy(),
                        )
                    )

                return InternalCycleResult(
                    observed=observed,
                    state_updated=state_updated,
                    work_available=work_available,
                    action_needed=action_needed,
                    plan_created=plan_created,
                    plan=plan,
                    execution_started=execution_started,
                    execution_result=execution_result,
                    evaluation=None,
                    recovery_result=None,
                    timestamp=datetime.now().astimezone(),
                    initiative_result=self.last_initiative_result,
                )

            goal = self.goals.get_goal(executed_goal_id)

            if goal is not None and execution_result.success:
                self.goals.complete_goal(executed_goal_id)

            if self.events is not None:
                self.events.publish(
                    NiraEvent(
                        name="autonomy.execution_completed",
                        data=self.last_action_feedback.copy(),
                    )
                )

            if self.evaluation_engine is not None:
                evaluation = self.evaluation_engine.evaluate(
                    execution_result
                )

                if self.experience_journal is not None:
                    try:
                        from learning.experience.models import ExperienceEntry, ExperienceOutcome
                        successful_tools = []
                        failed_tools = []
                        for step in plan.steps:
                            action_name = getattr(step, "action_type", "") or getattr(step, "tool_name", "")
                            if step.status == "completed":
                                successful_tools.append(action_name)
                            elif step.status == "failed":
                                failed_tools.append(action_name)

                        entry = ExperienceEntry(
                            goal_id=executed_goal_id,
                            title=goal.title if goal is not None else executed_goal_id,
                            outcome=ExperienceOutcome.SUCCESS if execution_result.success else ExperienceOutcome.FAILURE,
                            duration_seconds=execution_result.duration_seconds if hasattr(execution_result, "duration_seconds") else 0.0,
                            successful_tools=successful_tools,
                            failed_tools=failed_tools,
                            failed_step_description=(
                                execution_result.failed_step.description
                                if execution_result.failed_step is not None
                                else None
                            ),
                            error_message=(
                                execution_result.last_result.error
                                if execution_result.last_result and execution_result.last_result.error
                                else None
                            ),
                            reflection_notes=f"Executed {execution_result.completed_steps}/{len(plan.steps)} steps."
                        )
                        self.experience_journal.record_entry(entry)
                    except Exception:
                        pass

                # Recover only failed executions.
                if not execution_result.success:
                    recovery_result = self.recover(
                        evaluation=evaluation,
                        execution_result=execution_result,
                        goal_id=executed_goal_id,
                    )

                    if (
                        recovery_result is not None
                        and recovery_result.action == "replan"
                        and recovery_result.new_plan is not None
                    ):
                        plan = recovery_result.new_plan

            if not execution_result.success:
                if (
                    recovery_result is None
                    or not recovery_result.recovered
                    or recovery_result.action == "stop"
                ):
                    if goal is not None:
                        goal.status = "failed"

        return InternalCycleResult(
            observed=observed,
            state_updated=state_updated,
            work_available=work_available,
            action_needed=action_needed,
            plan_created=plan_created,
            plan=plan,
            execution_started=execution_started,
            execution_result=execution_result,
            evaluation=evaluation,
            recovery_result=recovery_result,
            timestamp=datetime.now().astimezone(),
            initiative_result=self.last_initiative_result,
        )

    def observe(self) -> bool:
        recent_events = []

        if self.events is not None:
            recent_events = [
                {
                    "name": event.name,
                    "data": event.data,
                    "timestamp": event.timestamp.isoformat(),
                }
                for event in self.events.history[-20:]
            ]

        self.last_observation = self.observation_engine.observe(
            cycle_count=self.cycle_count,
            goals=self.goals,
            recent_events=recent_events,
            previous_action=self.last_action_feedback,
        )

        return True

    def update_internal_state(self) -> bool:
        return self.last_observation is not None

    def check_pending_work(self) -> bool:
        if self.goals.has_pending_work():
            self.idle_cycles = 0
            return True

        self.idle_cycles += 1
        if self.initiative_engine is not None:
            ctx = {
                "goals": self.goals,
                "idle_cycles": self.idle_cycles,
                "cycle_count": self.cycle_count,
                "has_pending_work": False,
            }
            self.last_initiative_result = self.initiative_engine.evaluate_initiative(
                ctx,
                goal_manager=self.goals,
            )
            if self.goals.has_pending_work():
                self.idle_cycles = 0
                return True

        return False

    def decide_action(self, work_available: bool) -> bool:
        if not work_available:
            self.last_decision = DecisionResult(
                action_needed=False,
                reason="No pending work.",
                confidence=1.0,
            )
            return False

        if self.last_observation is None:
            self.last_decision = DecisionResult(
                action_needed=True,
                reason="Pending work exists; observation unavailable.",
                confidence=0.5,
            )
            return True

        self.last_decision = self.decision_engine.decide(
            self.last_observation
        )

        # Preserve the existing goal-driven pipeline.
        return (
            self.last_decision.action_needed
            or self.goals.has_pending_work()
        )

    def ensure_plan(self) -> tuple[Plan | None, bool]:
        goal = self.goals.get_next_pending_goal()

        if goal is None:
            return None, False

        if goal.active_plan is not None:
            if goal.active_plan.has_failed_step and goal.active_plan.status == "failed":
                goal.active_plan = None
            else:
                return goal.active_plan, False

        if self.planner is None:
            return None, False

        plan = self.planner.create_plan(goal)

        return plan, True

    def execute_plan(
        self,
        plan: Plan,
    ) -> PlanExecutionResult | None:
        if self.plan_executor is None:
            return None

        self._current_executing_goal_id = plan.goal_id
        try:
            return self.plan_executor.execute(plan)
        finally:
            self._current_executing_goal_id = None

    def recover(
        self,
        evaluation: EvaluationResult,
        execution_result: PlanExecutionResult | None = None,
        goal_id: str | None = None,
    ) -> RecoveryResult | None:
        if self.recovery_engine is None:
            return None

        if goal_id is not None:
            goal = self.goals.get_goal(goal_id)
        else:
            goal = self.goals.get_next_pending_goal()

        if goal is None:
            return None

        return self.recovery_engine.recover(
            goal=goal,
            evaluation=evaluation,
            execution_result=execution_result,
        )
