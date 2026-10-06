from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """
    Standard result returned by a Nira tool execution.
    """

    success: bool
    tool_name: str
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert the result into a serializable dictionary."""

        return {
            "success": self.success,
            "tool_name": self.tool_name,
            "message": self.message,
            "data": self.data,
            "error": self.error,
            "verified": self.verified,
        }