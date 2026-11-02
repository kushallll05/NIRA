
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
            (step for step in self.steps if step.status == "pending"),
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
            step.status == "completed" for step in self.steps
        )

    @property
    def has_failed_step(self) -> bool:
        return any(step.status == "failed" for step in self.steps)


class PlanningEngine:
    """Create and validate structured plans for Nira's goals."""

    MAX_STEPS = 12
    MAX_STEP_LENGTH = 500
    MAX_GENERATION_ATTEMPTS = 2

    def __init__(self, model: LanguageModel) -> None:
        self.model = model

    def create_plan(self, goal: Goal) -> Plan:
        if not goal.title.strip():
            raise ValueError("Goal title cannot be empty.")

        prompt = (
            "Create a practical, minimal step-by-step plan for this goal.\n\n"
            f"Goal: {goal.title}\n"
            f"Description: {goal.description}\n\n"
            "IMPORTANT PLANNING RULES:\n"
            "1. Use the fewest steps needed to achieve the goal.\n"
            "2. Never add redundant actions.\n"
            "3. For opening a website, use one direct browser navigation action.\n"
            "4. Do not ask the user to tap an app icon when browser navigation "
            "already opens the requested website.\n"
            "5. Do not add verification steps unless they provide new evidence.\n"
            "6. Do not invent UI elements or assume an application has an icon.\n"
            "7. Keep every step executable using the available tools.\n\n"
            f"Return ONLY valid JSON with 1 to {self.MAX_STEPS} steps "
            'in this format: {"steps": ["step 1", "step 2"]}'
        )

        last_error: ValueError | None = None

        for attempt in range(self.MAX_GENERATION_ATTEMPTS):
            if attempt == 1:
                prompt = (
                    "Your previous response did not follow the required "
                    "JSON format.\n"
                    f"Validation error: {last_error}\n\n"
                    "Generate a new plan. Return ONLY a valid JSON object "
                    'with a "steps" array containing strings. '
                    "Do not include explanations, Markdown, or code fences.\n\n"
                    f"Goal: {goal.title}\n"
                    f"Description: {goal.description}"
                )

            response = self.model.generate(
                prompt=prompt,
                system_prompt=self._system_prompt(),
            )

            try:
                plan = self._parse_plan(goal=goal, response=response)
                goal.active_plan = plan
                return plan
            except ValueError as error:
                last_error = error

        raise ValueError(
            f"Planning failed after {self.MAX_GENERATION_ATTEMPTS} "
            f"attempts: {last_error}"
        )

    def _parse_plan(self, goal: Goal, response: str) -> Plan:
        if not isinstance(response, str) or not response.strip():
            raise ValueError("Planning model returned an empty response.")

        text = response.strip()

        fenced = re.fullmatch(
            r"```(?:json)?\s*(.*?)\s*```",
            text,
            flags=re.IGNORECASE | re.DOTALL,
        )

        if fenced:
            text = fenced.group(1).strip()

        data = self._extract_json(text)

        if not isinstance(data, dict):
            raise ValueError("Planning response must be a JSON object.")

        if set(data.keys()) != {"steps"}:
            raise ValueError(
                'Planning response must contain only a "steps" field.'
            )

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

        is_open_goal = bool(
            re.match(
                r"^(?:please\s+)?(?:open|launch|visit|go to|navigate to)\s+",
                goal.title.strip(),
                flags=re.IGNORECASE,
            )
        )
        target = ""
        if is_open_goal:
            m = re.match(
                r"^(?:please\s+)?(?:open|launch|visit|go to|navigate to)\s+(?:the\s+)?(?:['\"])?([a-zA-Z0-9_.-]+)",
                goal.title.strip(),
                flags=re.IGNORECASE,
            )
            if m:
                target = m.group(1).lower()

        filtered_steps: list[str] = []
        has_navigated = False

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

            if is_open_goal and has_navigated and self._is_redundant_followup(description, target):
                continue

            filtered_steps.append(description)
            has_navigated = True

        for description in filtered_steps:
            plan_steps.append(PlanStep(description=description))

        return Plan(
            goal_id=goal.goal_id,
            steps=plan_steps,
        )

    @staticmethod
    def _is_redundant_followup(step_desc: str, target: str) -> bool:
        lowered = step_desc.lower()
        if "in browser navigation" in lowered:
            return True
        if any(term in lowered for term in ("app icon", "icon", "logo")):
            if any(verb in lowered for verb in ("click", "tap", "select", "press")):
                return True
        if target and target in lowered:
            if any(verb in lowered for verb in ("click", "tap", "select")):
                return True
        return False

    @staticmethod
    def _extract_json(text: str) -> dict:
        decoder = json.JSONDecoder()

        for index, character in enumerate(text):
            if character != "{":
                continue

            try:
                data, _ = decoder.raw_decode(text[index:])
            except json.JSONDecodeError:
                continue

            if isinstance(data, dict):
                return data

        raise ValueError("Planning model returned invalid JSON.")

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are Nira's planning component. "
            "Break goals into clear, practical, ordered steps. "
            "Prefer the shortest executable plan. "
            "For website navigation, use direct browser navigation. "
            "Never create redundant clicks, app-icon actions, or "
            "unnecessary follow-up steps after successful navigation. "
            "Only use actions supported by available tools. "
            "Plans describe intended work only; never claim steps "
            "have been executed. Do not include credentials or "
            "unrestricted privileged actions. Return only valid JSON "
            'with a "steps" array of strings.'
        )
