import json
from dataclasses import dataclass
from typing import Any

from cognition.model import LanguageModel
from tools.action import Action
from tools.registry import ToolRegistry


@dataclass
class ToolSelection:
    success: bool
    action: Action | None = None
    error: str | None = None


class ToolSelector:
    """
    Converts Nira's intended action into a structured tool action.

    It selects a tool but does not execute it.
    """

    def __init__(
        self,
        model: LanguageModel,
        registry: ToolRegistry,
    ) -> None:
        self.model = model
        self.registry = registry

    def select(
        self,
        instruction: str,
    ) -> ToolSelection:
        if not instruction.strip():
            return ToolSelection(
                success=False,
                error="Instruction cannot be empty.",
            )

        prompt = self._build_prompt(instruction)

        response = self.model.generate(
            prompt=prompt,
            system_prompt=self._system_prompt(),
        )

        return self._parse_response(
            instruction=instruction,
            response=response,
        )

    def _build_prompt(self, instruction: str) -> str:
        tools = []

        for tool in self.registry.list_tools():
            tools.append(
                {
                    "name": tool.name,
                    "description": tool.description,
                    "risk_level": tool.risk_level,
                }
            )

        return (
            "Select the best tool for the instruction.\n\n"
            f"Instruction: {instruction}\n\n"
            f"Available tools:\n{json.dumps(tools, indent=2)}\n\n"
            "Return ONLY valid JSON:\n"
            '{"tool_name": "tool.name", "arguments": {}}'
        )

    def _parse_response(
        self,
        instruction: str,
        response: str,
    ) -> ToolSelection:
        try:
            data = json.loads(response)
        except json.JSONDecodeError:
            return ToolSelection(
                success=False,
                error="Tool selector returned invalid JSON.",
            )

        tool_name = data.get("tool_name")
        arguments = data.get("arguments", {})

        if not isinstance(tool_name, str) or not tool_name.strip():
            return ToolSelection(
                success=False,
                error="Tool selector did not provide a valid tool name.",
            )

        if not isinstance(arguments, dict):
            return ToolSelection(
                success=False,
                error="Tool arguments must be an object.",
            )

        if not self.registry.has(tool_name):
            return ToolSelection(
                success=False,
                error=f"Selected tool is not registered: {tool_name}",
            )

        action = Action(
            tool_name=tool_name,
            arguments=arguments,
            description=instruction,
        )

        return ToolSelection(
            success=True,
            action=action,
        )

    @staticmethod
    def _system_prompt() -> str:
        return (
            "You are Nira's tool selection component. "
            "Choose only from the provided tools. "
            "Never invent tool names. "
            "Never execute tools. "
            "Never include shell commands, credentials, "
            "or unrestricted privileged operations."
        )