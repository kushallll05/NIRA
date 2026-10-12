
from security.authorization.authorization import AuthorizationEngine
from security.authorization.approval import ApprovalStatus
from tools.executor import ToolExecutor
from tools.registry import ToolRegistry
from tools.result import ToolResult


class FakeTool:
    name = "test.controlled"
    description = "Tool used for approval tests."
    risk_level = "sensitive"
    argument_schema = {"value": "string"}
    optional_arguments = set()

    def __init__(self):
        self.calls = []

    def execute(self, arguments):
        self.calls.append(dict(arguments))
        return ToolResult(
            success=True,
            tool_name=self.name,
            message="Executed",
        )


def make_executor():
    registry = ToolRegistry()
    tool = FakeTool()
    registry.register(tool)

    executor = ToolExecutor(
        registry=registry,
        authorization=AuthorizationEngine(),
    )
    return executor, tool


def test_confirmation_creates_request_without_execution():
    executor, tool = make_executor()

    result = executor.execute(
        "test.controlled",
        {"value": "original"},
    )

    assert not result.success
    assert result.data["approval_status"] == "pending"
    assert tool.calls == []


def test_approved_request_executes_stored_arguments():
    executor, tool = make_executor()

    result = executor.execute(
        "test.controlled",
        {"value": "original"},
    )
    request_id = result.data["approval_request_id"]

    executor.approval_manager.decide(request_id, approved=True)
    executed = executor.execute_approved(request_id)

    assert executed.success
    assert tool.calls == [{"value": "original"}]


def test_pending_request_cannot_execute():
    executor, tool = make_executor()

    result = executor.execute(
        "test.controlled",
        {"value": "original"},
    )

    blocked = executor.execute_approved(
        result.data["approval_request_id"]
    )

    assert not blocked.success
    assert tool.calls == []


def test_rejected_request_cannot_execute():
    executor, tool = make_executor()

    result = executor.execute(
        "test.controlled",
        {"value": "original"},
    )
    request_id = result.data["approval_request_id"]

    executor.approval_manager.decide(request_id, approved=False)
    blocked = executor.execute_approved(request_id)

    assert not blocked.success
    assert tool.calls == []


def test_returned_request_cannot_mutate_stored_arguments():
    executor, tool = make_executor()

    result = executor.execute(
        "test.controlled",
        {"value": "original"},
    )
    request_id = result.data["approval_request_id"]

    request = executor.approval_manager.get(request_id)
    request.arguments["value"] = "tampered"

    executor.approval_manager.decide(request_id, approved=True)
    executor.execute_approved(request_id)

    assert tool.calls == [{"value": "original"}]
