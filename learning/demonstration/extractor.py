from typing import Any

from learning.demonstration.models import ActionRecord, Workflow, WorkflowStep


class WorkflowExtractor:
    """
    Extracts, cleans, and synthesizes a structured, reusable Workflow
    from a raw sequence of demonstrated actions.
    """

    TOOL_MAPPINGS: dict[str, str] = {
        "launch_app": "desktop.launch_app",
        "open_app": "desktop.launch_app",
        "close_app": "desktop.close_app",
        "open_url": "browser.open",
        "navigate": "browser.navigate",
        "search": "browser.search",
        "web_search": "web.search",
        "click": "desktop.mouse_click",
        "browser_click": "browser.click",
        "type": "desktop.type_text",
        "browser_type": "browser.type",
        "hotkey": "desktop.press_hotkey",
        "read_file": "file.read_text",
        "write_file": "file.write_text",
    }

    def extract_workflow(
        self,
        actions: list[ActionRecord],
        title: str,
        description: str = "",
        trigger_phrases: list[str] | None = None,
        parameter_names: list[str] | None = None,
    ) -> Workflow:
        """
        Processes raw recorded actions into a clean, parameterized Workflow.
        """
        cleaned_actions = self._clean_actions(actions)
        steps: list[WorkflowStep] = []

        param_set = set(parameter_names or [])

        for idx, act in enumerate(cleaned_actions, start=1):
            tool_name = self.TOOL_MAPPINGS.get(act.action_type, act.action_type)
            args = self._build_tool_arguments(act.action_type, act.target, act.value, act.metadata)
            desc = self._describe_step(act.action_type, act.target, act.value)

            steps.append(
                WorkflowStep(
                    step_index=idx,
                    description=desc,
                    tool_name=tool_name,
                    tool_arguments=args,
                )
            )

        parameters = [{"name": p, "description": f"Parameter: {p}"} for p in sorted(param_set)]

        return Workflow(
            title=title,
            description=description or f"Workflow learned from demonstration: {title}",
            trigger_phrases=list(trigger_phrases or [title.lower()]),
            parameters=parameters,
            steps=steps,
        )

    def _clean_actions(self, actions: list[ActionRecord]) -> list[ActionRecord]:
        """Deduplicate rapid duplicate actions and filter empty events."""
        cleaned: list[ActionRecord] = []
        for act in actions:
            # Skip empty type events
            if act.action_type in ("type", "browser_type") and not act.value:
                continue

            # Skip duplicate clicks at identical target within 0.3s
            if cleaned:
                prev = cleaned[-1]
                if (
                    prev.action_type == act.action_type == "click"
                    and prev.target == act.target
                    and abs((act.timestamp - prev.timestamp).total_seconds()) < 0.3
                ):
                    continue

            cleaned.append(act)
        return cleaned

    def _build_tool_arguments(
        self,
        action_type: str,
        target: str,
        value: Any,
        metadata: dict[str, Any],
    ) -> dict[str, Any]:
        """Map raw target and value into structured tool arguments."""
        if action_type in ("launch_app", "open_app"):
            return {"app_name": target}
        if action_type == "close_app":
            return {"app_name": target}
        if action_type in ("open_url", "navigate"):
            return {"url": target}
        if action_type in ("search", "web_search"):
            return {"query": str(value or target)}
        if action_type == "browser_click":
            return {"selector": target}
        if action_type == "click":
            args = {}
            if isinstance(value, (list, tuple)) and len(value) >= 2:
                args["x"], args["y"] = value[0], value[1]
            return args
        if action_type == "browser_type":
            return {"selector": target, "text": str(value or "")}
        if action_type == "type":
            return {"text": str(value or "")}
        if action_type == "hotkey":
            return {"keys": value if isinstance(value, list) else [str(value)]}
        if action_type == "read_file":
            return {"path": target}
        if action_type == "write_file":
            return {"path": target, "content": str(value or "")}

        # Generic fallback
        args = dict(metadata)
        if target:
            args["target"] = target
        if value is not None:
            args["value"] = value
        return args

    def _describe_step(self, action_type: str, target: str, value: Any) -> str:
        """Generate human-readable step description."""
        if action_type in ("launch_app", "open_app"):
            return f"Launch application '{target}'"
        if action_type == "close_app":
            return f"Close application '{target}'"
        if action_type in ("open_url", "navigate"):
            return f"Navigate browser to '{target}'"
        if action_type in ("search", "web_search"):
            return f"Search web for '{value or target}'"
        if action_type in ("type", "browser_type"):
            return f"Type text into {target or 'active window'}"
        if action_type == "hotkey":
            return f"Press hotkey '{value}'"
        if action_type == "read_file":
            return f"Read document from '{target}'"
        if action_type == "write_file":
            return f"Write text to '{target}'"
        return f"Perform action '{action_type}' on '{target}'"

