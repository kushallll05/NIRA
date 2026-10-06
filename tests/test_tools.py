from typing import Any

from tools.base import Tool
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult


class FakeTool(Tool):
    name = "test.echo"
    description = "Returns the provided message."
    risk_level = "safe"

    def execute(
        self,
        arguments: dict[str, Any],
    ) -> ToolResult:
        message = arguments.get("message", "")

        return ToolResult(
            success=True,
            tool_name=self.name,
            message=message,
            data={
                "echo": message,
            },
            verified=True,
        )


def test_tool_registry_registers_and_retrieves_tool() -> None:
    registry = ToolRegistry()
    tool = FakeTool()

    registry.register(tool)

    assert registry.has("test.echo")
    assert registry.get("test.echo") is tool
    assert len(registry.list_tools()) == 1


def test_tool_registry_rejects_duplicate_tool() -> None:
    registry = ToolRegistry()

    registry.register(FakeTool())

    try:
        registry.register(FakeTool())
        assert False
    except ValueError as error:
        assert "already registered" in str(error)


def test_tool_executor_executes_registered_tool() -> None:
    registry = ToolRegistry()
    registry.register(FakeTool())

    executor = ToolExecutor(registry)

    result = executor.execute(
        "test.echo",
        {
            "message": "Hello Nira",
        },
    )

    assert result.success
    assert result.verified
    assert result.message == "Hello Nira"
    assert result.data["echo"] == "Hello Nira"


def test_tool_executor_rejects_unknown_tool() -> None:
    registry = ToolRegistry()
    executor = ToolExecutor(registry)

    result = executor.execute(
        "does.not.exist",
    )

    assert not result.success
    assert not result.verified
    assert "Unknown tool" in result.error


def test_tool_executor_handles_tool_failure() -> None:
    class FailingTool(Tool):
        name = "test.failure"

        def execute(
            self,
            arguments: dict[str, Any],
        ) -> ToolResult:
            raise RuntimeError("Something went wrong")

    registry = ToolRegistry()
    registry.register(FailingTool())

    executor = ToolExecutor(registry)

    result = executor.execute(
        "test.failure",
    )

    assert not result.success
    assert not result.verified
    assert result.error == "Something went wrong"