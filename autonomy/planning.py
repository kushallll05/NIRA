
import difflib
import json
import re
from dataclasses import dataclass, field
from uuid import uuid4

from autonomy.goals import Goal
from cognition.model import LanguageModel
from tools.action import Action
from tools.browser.browser import clean_search_query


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

        url_target = self._extract_direct_url_goal(goal.title)
        if not url_target and goal.description:
            url_target = self._extract_direct_url_goal(goal.description)
        if url_target:
            plan = Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Read and extract content from {url_target}")],
            )
            goal.active_plan = plan
            return plan

        yt_query = self._extract_youtube_search_query(goal.title)
        if not yt_query and goal.description:
            yt_query = self._extract_youtube_search_query(goal.description)
        if yt_query:
            plan = Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Search YouTube for {yt_query}")],
            )
            goal.active_plan = plan
            return plan

        research_query = self._extract_research_query(goal.title)
        if not research_query and goal.description:
            research_query = self._extract_research_query(goal.description)
        if research_query:
            plan = Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Research {research_query}")],
            )
            goal.active_plan = plan
            return plan

        google_query = self._extract_google_search_query(goal.title)
        if not google_query and goal.description:
            google_query = self._extract_google_search_query(goal.description)
        if google_query:
            is_google_explicit = "google" in (goal.title or "").lower() or "google" in (goal.description or "").lower()
            step_desc = f"Search Google for {google_query}" if is_google_explicit else f"Search for {google_query}"
            plan = Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=step_desc)],
            )
            goal.active_plan = plan
            return plan

        switch_target = self._extract_switch_tab_target(goal.title)
        if not switch_target and goal.description:
            switch_target = self._extract_switch_tab_target(goal.description)
        if switch_target is not None:
            plan = Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Switch to tab {switch_target}" if switch_target else "Switch to previous tab")],
            )
            goal.active_plan = plan
            return plan

        single_step = self._extract_direct_single_step(goal.title)
        if not single_step and goal.description:
            single_step = self._extract_direct_single_step(goal.description)
        if single_step:
            plan = Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=single_step)],
            )
            goal.active_plan = plan
            return plan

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
        url_target = self._extract_direct_url_goal(goal.title)
        if not url_target and goal.description:
            url_target = self._extract_direct_url_goal(goal.description)
        if url_target:
            return Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Read and extract content from {url_target}")],
            )

        yt_query = self._extract_youtube_search_query(goal.title)
        if not yt_query and goal.description:
            yt_query = self._extract_youtube_search_query(goal.description)
        if yt_query:
            return Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Search YouTube for {yt_query}")],
            )

        research_query = self._extract_research_query(goal.title)
        if not research_query and goal.description:
            research_query = self._extract_research_query(goal.description)
        if research_query:
            return Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Research {research_query}")],
            )

        google_query = self._extract_google_search_query(goal.title)
        if not google_query and goal.description:
            google_query = self._extract_google_search_query(goal.description)
        if google_query:
            is_google_explicit = "google" in (goal.title or "").lower() or "google" in (goal.description or "").lower()
            step_desc = f"Search Google for {google_query}" if is_google_explicit else f"Search for {google_query}"
            return Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=step_desc)],
            )

        switch_target = self._extract_switch_tab_target(goal.title)
        if not switch_target and goal.description:
            switch_target = self._extract_switch_tab_target(goal.description)
        if switch_target is not None:
            return Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=f"Switch to tab {switch_target}" if switch_target else "Switch to previous tab")],
            )

        single_step = self._extract_direct_single_step(goal.title)
        if not single_step and goal.description:
            single_step = self._extract_direct_single_step(goal.description)
        if single_step:
            return Plan(
                goal_id=goal.goal_id,
                steps=[PlanStep(description=single_step)],
            )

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
        compound_terms = (" and ", " then ", " to search ", " search ", " play ", " download ", " watch ")
        is_pure_open_goal = is_open_goal and not any(kw in goal.title.lower() for kw in compound_terms)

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

            if has_navigated and (is_pure_open_goal or self._is_redundant_followup(description, target)):
                continue

            filtered_steps.append(description)
            lowered = description.lower()
            if not any(g in lowered for g in ("open the browser", "open browser", "open your preferred")):
                has_navigated = True
            elif len(filtered_steps) > 1:
                has_navigated = True

        if is_pure_open_goal and len(filtered_steps) > 1:
            if any(g in filtered_steps[0].lower() for g in ("open the browser", "open browser", "open your preferred")):
                filtered_steps.pop(0)

        for description in filtered_steps:
            plan_steps.append(PlanStep(description=description))

        if not plan_steps and steps:
            for step in steps:
                if isinstance(step, str) and step.strip():
                    plan_steps.append(PlanStep(description=step.strip()))

        return Plan(
            goal_id=goal.goal_id,
            steps=plan_steps,
        )

    @staticmethod
    def _extract_youtube_search_query(text: str) -> str | None:
        yt_synonyms = r"(?:youtube|yotube|youtub|yt|you\s+tube)"
        patterns = (
            rf"^(?:please\s+)?(?:open|launch)\s+{yt_synonyms}\s+(?:and|then|to)\s+(?:search(?:\s+for)?|find|play|watch|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:open|launch)\s+{yt_synonyms}\s+(?:search(?:\s+for)?|find|play|watch|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:in|on|at|from)\s+{yt_synonyms}\s+(?:search(?:\s+for)?|find|play|watch|look\s+up)\s+(.+)$",
            rf"^(?:please\s+)?(?:search\s+(?:on|in)\s+{yt_synonyms}(?:\s+for)?\s+)(.+)$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up|look\s+for|play|watch|show)\s+(.+?)\s+(?:in|on|at|from)\s+{yt_synonyms}$",
            rf"^(?:please\s+)?(?:search\s+for|search|find|play)\s+{yt_synonyms}(?:\s+for)?\s+(.+)$",
            rf"^(?:please\s+)?(?:{yt_synonyms}\s+search(?:\s+for)?\s+)(.+)$",
        )
        for pattern in patterns:
            match = re.match(pattern, text.strip(), flags=re.IGNORECASE)
            if match:
                raw_query = match.group(1).strip().strip("'\"")
                cleaned = re.sub(
                    r"^(?:please\s+)?(?:find|search\s+for|search|look\s+up|look\s+for|play|show|watch|open)\s+",
                    "",
                    raw_query,
                    flags=re.IGNORECASE,
                ).strip()
                cleaned = re.sub(
                    rf"\s+(?:in|on|at|from)\s+(?:the\s+)?{yt_synonyms}\b.*$",
                    "",
                    cleaned,
                    flags=re.IGNORECASE,
                ).strip()
                cleaned = re.sub(
                    r"\s+(?:for\s+(?:me|us)|please|pls|now|right\s+now)$",
                    "",
                    cleaned,
                    flags=re.IGNORECASE,
                ).strip()
                query = cleaned.strip("'\"")
                if query and query.lower() not in ("for me", "for us", "me", "us", "please", "pls"):
                    return query
        return None

    @staticmethod
    def _extract_google_search_query(text: str) -> str | None:
        if not text:
            return None
        lowered = text.strip().lower()
        google_synonyms = r"(?:google|googel|googl|gogel)"

        # 1. Platform-first: in/on/at/from google search/find <query>
        p1 = re.match(
            rf"^(?:please\s+)?(?:in|on|at|from)\s+(?:the\s+)?{google_synonyms}\s+(?:search\s+for|search|find|look\s+up|look\s+for)\s+(.+)$",
            lowered,
        )
        if p1:
            raw = p1.group(1).strip()
            return clean_search_query(raw) or raw

        # 2. Search Google for / Search on Google for <query>
        p2 = re.match(
            rf"^(?:please\s+)?search\s+(?:on\s+|in\s+)?{google_synonyms}(?:\s+for)?\s+(.+)$",
            lowered,
        )
        if p2:
            raw = p2.group(1).strip()
            return clean_search_query(raw) or raw

        # 3. Google search for <query>
        p3 = re.match(
            rf"^(?:please\s+)?{google_synonyms}\s+(?:search\s+for|search|find)\s+(.+)$",
            lowered,
        )
        if p3:
            raw = p3.group(1).strip()
            return clean_search_query(raw) or raw

        # 4. Search for <query> in/on Google
        p4 = re.match(
            rf"^(?:please\s+)?(?:search\s+for|search|find|look\s+up)\s+(.+?)\s+(?:in|on|at|from)\s+{google_synonyms}$",
            lowered,
        )
        if p4:
            raw = p4.group(1).strip()
            return clean_search_query(raw) or raw

        # 5. Open Google and search for <query>
        p5 = re.match(
            rf"^(?:please\s+)?(?:open|launch)\s+{google_synonyms}\s+(?:and|then|to)\s+(?:search\s+for|search|find|look\s+up)\s+(.+)$",
            lowered,
        )
        if p5:
            raw = p5.group(1).strip()
            return clean_search_query(raw) or raw

    @staticmethod
    def _extract_direct_url_goal(text: str) -> str | None:
        if not text:
            return None
        match = re.search(r"https?://[^\s<>'\"]+", text)
        if match:
            return match.group(0).rstrip(".,;)\"'>")
        return None

    @staticmethod
    def _clean_research_topic(raw: str) -> str:
        cleaned = raw.strip().strip("'\"")
        cleaned = re.sub(r"[\.!?]+$", "", cleaned).strip()
        cleaned = re.sub(
            r"\s+(?:for\s+(?:me|us)|please|pls|now|right\s+now)$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        # Autocorrect common entity and brand typos
        entity_typos = {
            r"\bnivida\b": "nvidia",
            r"\bgoogel\b": "google",
            r"\bgoogl\b": "google",
            r"\bamdd\b": "amd",
            r"\byotube\b": "youtube",
            r"\byoutub\b": "youtube",
            r"\bchs\b": "the",
            r"\bths\b": "the",
            r"\blatly\b": "lately",
            r"\bchcek\b": "check",
        }
        for pat, repl in entity_typos.items():
            cleaned = re.sub(pat, repl, cleaned, flags=re.IGNORECASE)
        # Strip trailing search/verification directives if attached to query
        cleaned = re.sub(
            r"\s*[\.\?!;]?\s*(?:search\s+recent\s+reports|explain\s+what\s+is\s+confirmed|and\s+explain\s+what\s+is\s+confirmed).*$",
            "",
            cleaned,
            flags=re.IGNORECASE,
        ).strip()
        return cleaned

    @staticmethod
    def _extract_research_query(text: str) -> str | None:
        if not text:
            return None
        raw_text = text.strip()

        # 1. Direct research / web research / learn about / do research on
        p1 = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:research|web\s+research|learn\s+about|do\s+research\s+on)\s+(.+)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p1:
            raw = p1.group(1).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(raw)

        # 2. Scrape / check online / scrape more information / gather information
        p_scrape = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:(?:(?:ch[eck]*k|ch?eck|chekc|chcek|chek)\s+online(?:\s+(?:and|to)\s+(?:scrape|search|find|gather))?)|scrape(?:\s+(?:the\s+web|online))?|gather|fetch)(?:\s+(?:more\s+)?(?:info|information|details|data))?(?:\s+(?:about|on|for|regarding))?\s+(.+)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p_scrape:
            raw = p_scrape.group(1).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(raw)

        # 3. Find [N] [reliable] sources explaining/about/on/for <topic>
        p2 = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:find|search\s+for|look\s+for|get|give\s+me)\s+(?:\w+\s+)?(?:reliable\s+|good\s+)?sources\s+(?:explaining|about|on|for)\s+(.+)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p2:
            raw = p2.group(1).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(raw)

        # 4. Find info / information on/about <topic>
        p3 = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:find|look\s+up|gather|search\s+for)\s+(?:more\s+)?(?:info|information|details|data)\s+(?:on|about|for|regarding)\s+(.+)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p3:
            raw = p3.group(1).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(raw)

        # 5. What are the latest / recent developments / news in/on <topic>
        p4 = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:(?:what\s+(?:are|is)\s+(?:the\s+)?)?|(?:tell\s+me\s+about\s+(?:the\s+)?))?(latest|recent|current)\s+(.+)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p4:
            qualifier = p4.group(1).lower()
            raw = p4.group(2).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(f"{qualifier} {raw}")

        # 6. Explicit web search: search the web for <query> / search web for <query> / search online for <query>
        p_web = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:search|look\s+up)\s+(?:the\s+web|the\s+internet|web|online)\s+(?:for\s+)?(.+)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p_web and "youtube" not in raw_text.lower():
            raw = p_web.group(1).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(raw)

        # 7. What's happening with / what happened to / case happening of
        p_happening = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|hi|hello|bro|dude|please|pls|just|now|can\s+(?:you|u|uh))\s+)*(?:what(?:'s|\s+is|\s+are)\s+(?:the\s+)?(?:case\s+)?(?:happening\s+(?:of|with)|happening)?|what\s+happened\s+(?:to|with)|what\s+ths\s+case|what\s+is\s+case|what\s+the\s+case)\s+(.+?)(?:\?|$)",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p_happening:
            raw = p_happening.group(1).strip().strip("'\"")
            return PlanningEngine._clean_research_topic(raw)

        # 8. Web explore/visit news clauses
        p_explore = re.match(
            r"^(?:(?:please|now|just)\s+)*(?:explore|visit)\s+(?:the\s+)?(.+?)(?:\s+section|\s+page|\s+portal)?\s+(?:on|in|from|at)\s+(?:the\s+)?(?:website\s+(?:of\s+)?)?(.+?)(?:\s+for\s+.*)?$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p_explore:
            sec = p_explore.group(1).strip()
            return PlanningEngine._clean_research_topic(sec)

        p_news_sites = re.match(
            r"^(?:visit\s+(?:the\s+)?latest\s+(.+?)\s+news\s+(?:from|on|in)\s+top\s+tech\s+websites.*)$",
            raw_text,
            flags=re.IGNORECASE,
        )
        if p_news_sites:
            sec = p_news_sites.group(1).strip()
            return PlanningEngine._clean_research_topic(f"latest {sec} news")

        return None

    @staticmethod
    def _extract_switch_tab_target(text: str) -> str | None:
        if not text:
            return None
        lowered = text.strip().lower()
        if lowered in (
            "switch back",
            "switch tab",
            "go back",
            "switch to previous tab",
            "switch to prev tab",
            "previous tab",
            "prev tab",
        ):
            return "previous"
        if lowered in (
            "switch to next tab",
            "next tab",
        ):
            return "next"

        match = re.match(
            r"^(?:please\s+)?(?:switch\s+(?:back\s+)?(?:tab\s+)?(?:to\s+)?|switch\s+to\s+(?:tab\s+)?|switch\s+back\s+to\s+(?:the\s+)?(?:tab\s+)?|go\s+back\s+to\s+(?:the\s+)?(?:tab\s+)?)(?:the\s+)?(?:tab\s+)?['\"]?([a-zA-Z0-9_.-]+(?:\s+[a-zA-Z0-9_.-]+)*)?['\"]?(?:\s+tab)?$",
            lowered,
        )
        if match:
            target = (match.group(1) or "").strip().strip("'\"")
            if target.endswith(" tab"):
                target = target[:-4].strip()
            target = re.sub(
                r"\s+(?:for\s+(?:me|us)|please|pls|now)$",
                "",
                target,
                flags=re.IGNORECASE,
            ).strip()
            return target or "previous"
        return None

    @staticmethod
    def _extract_direct_single_step(text: str) -> str | None:
        if not text:
            return None
        lowered = text.strip().lower()

        known_targets = (
            "google", "chrome", "chromium", "whatsapp", "youtube",
            "notepad", "calculator", "paint", "explorer", "terminal",
            "powershell", "spotify", "discord", "slack", "teams",
            "firefox", "edge", "settings", "vlc", "steam",
            "instagram", "github", "reddit", "twitter", "facebook",
        )

        # Desktop commands
        is_website = any(
            k in lowered for k in (
                "http://", "https://", "www.", ".com", ".org", ".net", ".io",
                ".edu", ".gov", "youtube", "google", "instagram", "github",
                "reddit", "twitter", "facebook", "linkedin", "netflix", "twitch", "amazon",
            )
        )
        if not is_website:
            app_match = re.match(
                r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|bro|dude|please|pls|just|now)\s+)*(?:open|launch|start|run)\s+(?:the\s+)?([a-zA-Z0-9_.-]+(?:\s+[a-zA-Z0-9_.-]+)?)(?:\s+(?:app|application))?(?:\s+for\s+(?:me|us))?$",
                lowered,
            )
            if app_match:
                candidate = app_match.group(1).strip()
                if candidate not in ("tab", "tabs", "browser", "window", "search"):
                    close_c = difflib.get_close_matches(candidate.lower(), known_targets, n=1, cutoff=0.70)
                    if close_c:
                        candidate = close_c[0]
                    return f"Open {candidate}"

        close_match = re.match(
            r"^(?:(?:sari|seri|sarle|accha|ok|okay|hey|bro|dude|please|pls|just|now)\s+)*(?:close|quit|exit|kill|terminate)\s+(?:the\s+)?([a-zA-Z0-9_.-]+(?:\s+[a-zA-Z0-9_.-]+)?)(?:\s+(?:app|application|window))?(?:\s+for\s+(?:me|us))?$",
            lowered,
        )
        if close_match:
            candidate = close_match.group(1).strip()
            if candidate not in ("tab", "tabs", "browser"):
                close_c = difflib.get_close_matches(candidate.lower(), known_targets, n=1, cutoff=0.70)
                if close_c:
                    candidate = close_c[0]
                return f"Close {candidate}"

        if lowered in ("list apps", "list open apps", "list windows", "show open windows", "running apps"):
            return "list apps"

        if re.match(r"^(?:please\s+)?(minimize|maximize|restore)\s+(?:the\s+)?([a-zA-Z0-9_.-]+)", lowered):
            return text.strip()

        # File commands
        if re.match(r"^(?:please\s+)?(?:list\s+files|list\s+directory|list\s+folder)", lowered):
            return text.strip()

        if re.match(r"^(?:please\s+)?(?:read\s+file|read\s+text\s+from|read\s+document|read\s+pdf|read\s+doc|file\s+info|delete\s+file)", lowered):
            return text.strip()

        return None

    @staticmethod
    def _is_redundant_followup(step_desc: str, target: str) -> bool:
        lowered = step_desc.lower()
        if "in browser navigation" in lowered:
            return True
        if any(term in lowered for term in ("app icon", "icon", "logo", "homepage", "home page")):
            if any(verb in lowered for verb in ("click", "tap", "select", "press", "verify", "ensure", "locate")):
                return True
        if any(term in lowered for term in ("profile", "account", "feed", "dashboard", "settings", "menu", "explore", "reels", "login", "sign in")):
            if any(verb in lowered for verb in ("navigate", "go to", "click", "tap", "select", "open", "visit", "view", "locate")):
                return True
        if any(term in lowered for term in ("press enter", "press 'enter'", "press return", "wait for")):
            return True
        if target:
            clean_target = target.rstrip(".!?/ ").lower()
            clean_step = lowered.rstrip(".!?/ ")
            if clean_step in (clean_target, f"{clean_target}.com", f"www.{clean_target}.com"):
                return True
            if clean_target in lowered or (clean_target.split(".")[0] in lowered):
                if any(verb in lowered for verb in ("click", "tap", "select", "open", "visit", "navigate", "verify", "ensure", "locate")):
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
            "For researching topics, finding sources, or looking up facts, "
            "use a single step: 'Research <topic>'. "
            "For website navigation, use direct browser navigation. "
            "For web searches, use 'Search Google for <query>'. "
            "Never create redundant clicks, app-icon actions, or "
            "unnecessary follow-up steps after successful navigation. "
            "Only use actions supported by available tools. "
            "Plans describe intended work only; never claim steps "
            "have been executed. Do not include credentials or "
            "unrestricted privileged actions. Return only valid JSON "
            'with a "steps" array of strings.'
        )
