from dataclasses import dataclass
from datetime import datetime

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
        events: EventBus | None = None,
    ) -> None:
        self.goals = goals
        self.planner = planner
        self.plan_executor = plan_executor
        self.evaluation_engine = evaluation_engine
        self.recovery_engine = recovery_engine
        self.observation_engine = observation_engine or ObservationEngine()
        self.decision_engine = decision_engine or DecisionEngine()
        self.last_observation: ObservationSnapshot | None = None
        self.last_decision: DecisionResult | None = None
        self.cycle_count = 0
        self.events = events
        self.last_action_feedback: dict | None = None

    def run_cycle(self) -> InternalCycleResult:
        self.cycle_count += 1

        observed = self.observe()
        state_updated = self.update_internal_state()
        work_available = self.check_pending_work()
        action_needed = self.decide_action(
            work_available=work_available
        )

        plan_created = False
        plan = None

        if action_needed:
            plan, plan_created = self.ensure_plan()

        execution_started = False
        execution_result = None
        evaluation = None
        recovery_result = None

        if plan is not None and self.plan_executor is not None:
            execution_started = True
            execution_result = self.execute_plan(plan)
            
        if execution_result is not None:
            self.last_action_feedback = {
                "success": bool(getattr(execution_result, "success", False)),
                "goal_id": plan.goal_id,
                "plan_status": plan.status,
                "completed_steps": getattr(
                    execution_result, "completed_steps", None
                ),
                "failed_step": (
                    getattr(
                        getattr(execution_result, "failed_step", None),
                        "description",
                        None,
                    )
                ),
            }

            if self.events is not None:
                self.events.publish(
                    NiraEvent(
                        name="autonomy.execution_completed",
                        data=self.last_action_feedback.copy(),
                    )
                )


            if (
                execution_result is not None
                and self.evaluation_engine is not None
            ):
                evaluation = self.evaluation_engine.evaluate(
                    execution_result
                )

                recovery_result = self.recover(
                    evaluation=evaluation,
                    execution_result=execution_result,
                )

                if (
                    recovery_result is not None
                    and recovery_result.action == "replan"
                    and recovery_result.new_plan is not None
                ):
                    plan = recovery_result.new_plan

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
        return self.goals.has_pending_work()

    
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
        # A pending goal remains actionable even if observation is incomplete.
        return (
            self.last_decision.action_needed
            or self.goals.has_pending_work()
        )


    def ensure_plan(self) -> tuple[Plan | None, bool]:
        goal = self.goals.get_next_pending_goal()

        if goal is None:
            return None, False

        if goal.active_plan is not None:
            return goal.active_plan, False

        if self.planner is None:
            return None, False

        plan = self.planner.create_plan(goal)

        return plan, True

    def execute_plan(
        self,
        plan: Plan,
    ) -> PlanExecutionResult | None:
        if self.plan_executor is None or plan is None:
            return None


        return self.plan_executor.execute(plan)

    def recover(
        self,
        evaluation: EvaluationResult,
        execution_result: PlanExecutionResult | None = None,
    ) -> RecoveryResult | None:
        if self.recovery_engine is None:
            return None

        goal = self.goals.get_next_pending_goal()

        if goal is None:
            return None

        return self.recovery_engine.recover(
            goal=goal,
            evaluation=evaluation,
            execution_result=execution_result,
        )