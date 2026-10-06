import json
from dataclasses import dataclass, field
from uuid import uuid4

from autonomy.goals import Goal
from cognition.model import LanguageModel
from tools.action import Action


@dataclass
class PlanStep:
    """
    One step in a plan.
    """

    description: str
    step_id: str = field(
        default_factory=lambda: str(uuid4())
    )
    status: str = "pending"
    action: Action | None = None

    def attach_action(
        self,
        action: Action,
    ) -> None:
        """Attach the action that will execute this step."""
        self.action = action

    def mark_running(self) -> None:
        """Mark this plan step as currently executing."""
        self.status = "running"

    def mark_completed(self) -> None:
        """Mark this plan step as completed."""
        self.status = "completed"

    def mark_failed(self) -> None:
        """Mark this plan step as failed."""
        self.status = "failed"
@dataclass
class Plan:
    """
    A structured plan for accomplishing a goal.
    """

    goal_id: str
    steps: list[PlanStep] = field(
        default_factory=list
    )
    status: str = "pending"

    @property
    def current_step(self) -> PlanStep | None:
        """
        Return the first unfinished step.
        """

        for step in self.steps:
            if step.status == "pending":
                return step

        return None


class PlanningEngine:
    """
    Creates structured plans for Nira's goals.

    The language model proposes the plan, while this class
    validates and structures the result before anything can
    execute.
    """

    def __init__(
        self,
        model: LanguageModel,
    ) -> None:
        self.model = model

    def create_plan(
        self,
        goal: Goal,
    ) -> Plan:
        """
        Generate and validate a plan for a goal.
        """

        prompt = (
            "Create a practical step-by-step plan for this goal.\n\n"
            f"Goal: {goal.title}\n"
            f"Description: {goal.description}\n\n"
            "Return ONLY valid JSON in this format:\n"
            '{"steps": ["step 1", "step 2", "step 3"]}'
        )

        response = self.model.generate(
            prompt=prompt,
            system_prompt=self._system_prompt(),
        )

        plan = self._parse_plan(
         goal=goal,
         response=response,
)

        goal.active_plan = plan

        return plan

    def _parse_plan(
        self,
        goal: Goal,
        response: str,
    ) -> Plan:
        """
        Parse and validate the model's planning response.
        """

        try:
            data = json.loads(response)
        except json.JSONDecodeError as error:
            raise ValueError(
                "Planning model returned invalid JSON."
            ) from error

        steps = data.get("steps")

        if not isinstance(steps, list):
            raise ValueError(
                "Planning response must contain a steps list."
            )

        if not steps:
            raise ValueError(
                "Planning response must contain at least one step."
            )

        plan_steps: list[PlanStep] = []

        for step in steps:
            if not isinstance(step, str):
                raise ValueError(
                    "Every plan step must be a string."
                )

            description = step.strip()

            if not description:
                raise ValueError(
                    "Plan steps cannot be empty."
                )

            plan_steps.append(
                PlanStep(
                    description=description,
                )
            )

        return Plan(
            goal_id=goal.goal_id,
            steps=plan_steps,
        )

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are Nira's planning component. "
            "Break goals into clear, practical steps. "
            "Plans describe intended work only. "
            "Do not claim that any step has been executed. "
            "Do not include shell commands, credentials, "
            "or unrestricted privileged actions."
        )