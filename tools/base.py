from abc import ABC, abstractmethod
from typing import Any

from tools.result import ToolResult


class Tool(ABC):
    """
    Base interface for every tool Nira can use.
    """

    name: str = ""
    description: str = ""
    risk_level: str = "safe"

    @abstractmethod
    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        """
        Execute the tool with validated arguments.
        """
        raise NotImplementedError