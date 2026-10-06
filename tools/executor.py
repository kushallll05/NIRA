from typing import Any

from tools.action import Action
from tools.registry import ToolRegistry
from tools.result import ToolResult


class ToolExecutor:
    """
    Executes registered tools through a controlled interface.
    """

    def __init__(
        self,
        registry: ToolRegistry,
    ) -> None:
        self.registry = registry

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> ToolResult:
        """
        Execute a registered tool.
        """

        arguments = arguments or {}

        tool = self.registry.get(tool_name)

        if tool is None:
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=f"Unknown tool: {tool_name}",
            )

        try:
            result = tool.execute(arguments)

        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=str(error),
            )

        return result

    def execute_action(
        self,
        action: Action,
    ) -> ToolResult:
        """
        Execute a structured Nira action.
        """

        action.mark_running()

        result = self.execute(
            tool_name=action.tool_name,
            arguments=action.arguments,
        )

        if result.success:
            action.mark_completed()
        else:
            action.mark_failed()

        return result