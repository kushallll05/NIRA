from tools.base import Tool


class ToolRegistry:
    """
    Stores and retrieves tools available to Nira.
    """

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool by its unique name."""

        if not tool.name:
            raise ValueError(
                "A tool must have a name."
            )

        if tool.name in self._tools:
            raise ValueError(
                f"Tool already registered: {tool.name}"
            )

        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        """Retrieve a registered tool."""

        return self._tools.get(name)

    def has(self, name: str) -> bool:
        """Return whether a tool is registered."""

        return name in self._tools

    def list_tools(self) -> list[Tool]:
        """Return all registered tools."""

        return list(self._tools.values())