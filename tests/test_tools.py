from typing import Any

from tools.base import Tool
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult
from tools.action import Action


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
    
def test_action_starts_pending() -> None:
    action = Action(
        tool_name="test.echo",
        arguments={
            "message": "Hello",
        },
    )

    assert action.status == "pending"


def test_action_status_changes() -> None:
    action = Action(
        tool_name="test.echo",
    )

    action.mark_running()

    assert action.status == "running"

    action.mark_completed()

    assert action.status == "completed"


def test_executor_executes_action() -> None:
    registry = ToolRegistry()
    registry.register(FakeTool())

    executor = ToolExecutor(registry)

    action = Action(
        tool_name="test.echo",
        arguments={
            "message": "Action executed",
        },
    )

    result = executor.execute_action(action)

    assert result.success
    assert result.verified
    assert result.message == "Action executed"
    assert action.status == "completed"


def test_executor_marks_failed_action() -> None:
    class FailingTool(Tool):
        name = "test.action_failure"

        def execute(
            self,
            arguments: dict[str, Any],
        ) -> ToolResult:
            raise RuntimeError("Action failed")

    registry = ToolRegistry()
    registry.register(FailingTool())

    executor = ToolExecutor(registry)

    action = Action(
        tool_name="test.action_failure",
    )

    result = executor.execute_action(action)

    assert not result.success
    assert not result.verified
    assert action.status == "failed"    

def test_tool_executor_blocks_sensitive_tool() -> None:
    registry = ToolRegistry()

    tool = FakeTool()
    tool.name = "test.sensitive"
    tool.result = ToolResult(
        success=True,
        tool_name="test.sensitive",
        verified=True,
    )
    tool.risk_level = "sensitive"

    registry.register(tool)

    executor = ToolExecutor(registry)

    result = executor.execute("test.sensitive")

    assert result.success is False
    assert result.verified is False
    assert "confirmation" in result.error.lower()


def test_tool_executor_allows_safe_tool() -> None:
    registry = ToolRegistry()

    tool = FakeTool()
    tool.name = "test.safe"
    tool.result = ToolResult(
        success=True,
        tool_name="test.safe",
    verified=True,
)
    
    tool.risk_level = "safe"

    registry.register(tool)

    executor = ToolExecutor(registry)

    result = executor.execute("test.safe")

    assert result.success is True
    assert result.verified is True


def test_tool_executor_blocks_forbidden_tool() -> None:
    registry = ToolRegistry()

    tool = FakeTool()
    tool.name = "test.forbidden"
    tool.risk_level = "forbidden"

    registry.register(tool)

    executor = ToolExecutor(registry)

    result = executor.execute("test.forbidden")

    assert result.success is False
    assert result.tool_name == "test.forbidden"
    assert result.data.get("authorization_status") == "denied"