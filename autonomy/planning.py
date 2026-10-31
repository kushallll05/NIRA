
import json
import re
from dataclasses import dataclass, field
from uuid import uuid4

from autonomy.goals import Goal
from cognition.model import LanguageModel
from tools.action import Action


@dataclass
class PlanStep:
    """One step in a plan."""

    description: str
    step_id: str = field(default_factory=lambda: str(uuid4()))
    status: str = "pending"
    action: Action | None = None
    approval_request_id: str | None = None

    def set_approval_request(self, request_id: str) -> None:
        self.approval_request_id = request_id

    def clear_approval_request(self) -> None:
        self.approval_request_id = None

    def attach_action(self, action: Action) -> None:
        self.action = action

    def mark_running(self) -> None:
        self.status = "running"

    def mark_waiting_for_approval(self) -> None:
        self.status = "waiting_for_approval"

    def mark_pending(self) -> None:
        self.status = "pending"

    def mark_completed(self) -> None:
        self.status = "completed"

    def mark_failed(self) -> None:
        self.status = "failed"


@dataclass
class Plan:
    """A structured plan for accomplishing a goal."""

    goal_id: str
    steps: list[PlanStep] = field(default_factory=list)
    status: str = "pending"

    @property
    def current_step(self) -> PlanStep | None:
        return next(
            (
                step
                for step in self.steps
                if step.status == "pending"
            ),
            None,
        )

    @property
    def waiting_step(self) -> PlanStep | None:
        return next(
            (
                step
                for step in self.steps
                if step.status == "waiting_for_approval"
            ),
            None,
        )

    @property
    def is_waiting_for_approval(self) -> bool:
        return self.waiting_step is not None

    @property
    def is_complete(self) -> bool:
        return bool(self.steps) and all(
            step.status == "completed"
            for step in self.steps
        )

    @property
    def has_failed_step(self) -> bool:
        return any(
            step.status == "failed"
            for step in self.steps
        )


class PlanningEngine:
    """Create and validate structured plans for Nira's goals."""

    MAX_STEPS = 12
    MAX_STEP_LENGTH = 500

    def __init__(self, model: LanguageModel) -> None:
        self.model = model

    def create_plan(self, goal: Goal) -> Plan:
        if not goal.title.strip():
            raise ValueError("Goal title cannot be empty.")

        prompt = (
            "Create a practical step-by-step plan for this goal.\n\n"
            f"Goal: {goal.title}\n"
            f"Description: {goal.description}\n\n"
            f"Return ONLY valid JSON with 1 to {self.MAX_STEPS} steps "
            'in this format: {"steps": ["step 1", "step 2"]}'
        )

        response = self.model.generate(
            prompt=prompt,
            system_prompt=self._system_prompt(),
        )

        plan = self._parse_plan(goal=goal, response=response)
        goal.active_plan = plan
        return plan

    def _parse_plan(self, goal: Goal, response: str) -> Plan:
        if not isinstance(response, str) or not response.strip():
            raise ValueError("Planning model returned an empty response.")

        text = response.strip()

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            fenced = re.fullmatch(
                r"```(?:json)?\s*(.*?)\s*```",
                text,
                flags=re.IGNORECASE | re.DOTALL,
            )

            if not fenced:
                raise ValueError(
                    "Planning model returned invalid JSON."
                ) from None

            try:
                data = json.loads(fenced.group(1))
            except json.JSONDecodeError as error:
                raise ValueError(
                    "Planning model returned invalid JSON."
                ) from error

        if not isinstance(data, dict):
            raise ValueError("Planning response must be a JSON object.")

        steps = data.get("steps")

        if not isinstance(steps, list):
            raise ValueError(
                "Planning response must contain a steps list."
            )

        if not steps:
            raise ValueError(
                "Planning response must contain at least one step."
            )

        if len(steps) > self.MAX_STEPS:
            raise ValueError(
                f"Planning response cannot contain more than "
                f"{self.MAX_STEPS} steps."
            )

        plan_steps: list[PlanStep] = []

        for step in steps:
            if not isinstance(step, str):
                raise ValueError("Every plan step must be a string.")

            description = step.strip()

            if not description:
                raise ValueError("Plan steps cannot be empty.")

            if len(description) > self.MAX_STEP_LENGTH:
                raise ValueError(
                    f"Plan steps cannot exceed "
                    f"{self.MAX_STEP_LENGTH} characters."
                )

            plan_steps.append(
                PlanStep(description=description)
            )

        return Plan(
            goal_id=goal.goal_id,
            steps=plan_steps,
        )

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are Nira's planning component. "
            "Break goals into clear, practical, ordered steps. "
            "Plans describe intended work only; never claim steps "
            "have been executed. Do not include credentials or "
            "unrestricted privileged actions. Return only valid JSON "
            'with a "steps" array of strings.'
        )
