from typing import Any

from tools.base import Tool
from tools.crypto_security import CryptoSecurityToolkit
from tools.result import ToolResult


class GenerateHashTool(Tool):
    name = "generate_hash"
    description = "Generate a cryptographic hash of text."
    risk_level = "safe"
    argument_schema = {
        "data": "str",
        "algorithm": "str",
    }
    optional_arguments = {"algorithm"}

    def __init__(self):
        self.crypto = CryptoSecurityToolkit()

    def execute(self, arguments: dict[str, Any]) -> ToolResult:
        try:
            data = arguments["data"]
            algorithm = arguments.get("algorithm", "sha256")

            result = self.crypto.generate_hash(data, algorithm)

            return ToolResult(
                success=True,
                tool_name=self.name,
                data={"result": result},
            )
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=self.name,
                error=str(error),
            )