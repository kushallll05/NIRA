
from typing import Any

from tools.action import Action
from tools.registry import ToolRegistry
from tools.result import ToolResult

from security.authorization.authorization import AuthorizationEngine
from security.authorization.approval import (
    ApprovalManager,
    ApprovalStatus,
)

class ToolExecutor:
    """Executes tools through authorization and approval checks."""

    def __init__(
        self,
        registry: ToolRegistry,
        authorization: AuthorizationEngine | None = None,
        approval_manager: ApprovalManager | None = None,
    ) -> None:
        self.registry = registry
        self.authorization = (
            authorization
            if authorization is not None
            else AuthorizationEngine.from_file()
        )
        self.approval_manager = (
            approval_manager
            if approval_manager is not None
            else ApprovalManager()
        )
        self._pending_actions: dict[str, Action] = {}

    def _run_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
    ) -> ToolResult:
        tool = self.registry.get(tool_name)

        if tool is None:
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=f"Unknown tool: {tool_name}",
            )

        try:
            return tool.execute(arguments)
        except Exception as error:
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=str(error),
            )

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> ToolResult:
        arguments = arguments or {}
        tool = self.registry.get(tool_name)

        if tool is None:
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=f"Unknown tool: {tool_name}",
            )

        decision = self.authorization.authorize(tool)

        if decision.requires_confirmation:
            request = self.approval_manager.request(
                tool_name=tool_name,
                arguments=arguments,
                reason=decision.reason,
            )
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=decision.reason,
                data={
                    "authorization_status": "require_approval",
                    "approval_request_id": request.request_id,
                    "approval_status": request.status.value,
                },
            )

        if not decision.allowed and not decision.requires_confirmation:
            return ToolResult(
                success=False,
                tool_name=request.tool_name,
                error=decision.reason,
                data={"authorization_status": "denied"},
            )

        return self._run_tool(tool_name, arguments)

    def execute_approved(self, request_id: str) -> ToolResult:
        """Execute only an explicitly approved, still-authorized request."""
        request = self.approval_manager.get(request_id)

        if request is None:
            return ToolResult(
                success=False,
                tool_name="approval",
                error=f"Unknown approval request: {request_id}",
            )

        if request.status != ApprovalStatus.APPROVED:
            return ToolResult(
                success=False,
                tool_name=request.tool_name,
                error=f"Approval request is {request.status.value}.",
                data={"approval_status": request.status.value},
            )

        tool = self.registry.get(request.tool_name)

        if tool is None:
            return ToolResult(
                success=False,
                tool_name=request.tool_name,
                error=f"Unknown tool: {request.tool_name}",
            )

        
        # Recheck current policy before executing an approved request.
        decision = self.authorization.authorize(tool)

        if not decision.allowed and not decision.requires_confirmation:
            return ToolResult(
                success=False,
                tool_name=request.tool_name,
                error=decision.reason,
                data={"authorization_status": "denied"},
            )

        result = self._run_tool(
            request.tool_name,
            request.arguments,
        )

        
        
        if result.success:
            self.approval_manager.mark_executed(request_id)

            action = self._pending_actions.pop(request_id, None)
            if action is not None:
                action.mark_completed()
        else:
            action = self._pending_actions.get(request_id)
            if action is not None:
                action.mark_failed()

        return result



    
    
    def execute_action(self, action: Action) -> ToolResult:
        action.mark_running()

        result = self.execute(
            tool_name=action.tool_name,
            arguments=action.arguments,
        )

        data = result.data if isinstance(result.data, dict) else {}
        authorization_status = data.get("authorization_status")

        if authorization_status == "require_approval":
            action.mark_waiting_for_approval()

            request_id = data.get("approval_request_id")
            if request_id:
                self._pending_actions[request_id] = action

        elif result.success:
            action.mark_completed()
        else:
            action.mark_failed()

        return result


    
    
