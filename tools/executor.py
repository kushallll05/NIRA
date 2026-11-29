
from typing import Any, Callable

from core.events.event import NiraEvent
from core.events.types import (
    SECURITY_APPROVAL_REQUESTED,
    SECURITY_AUTHORIZED,
    SECURITY_DENIED,
    SECURITY_EMERGENCY_BLOCKED,
)
from guardian.audit.logger import AuditLogger
from security.authorization.approval import (
    ApprovalManager,
    ApprovalStatus,
)
from security.authorization.authorization import AuthorizationEngine
from tools.action import Action
from tools.registry import ToolRegistry
from tools.result import ToolResult


class ToolExecutor:
    """Executes tools through authorization, emergency stop, and approval checks."""

    def __init__(
        self,
        registry: ToolRegistry,
        authorization: AuthorizationEngine | None = None,
        approval_manager: ApprovalManager | None = None,
        emergency_stop_check: Callable[[], bool] | None = None,
        safe_mode_check: Callable[[], bool] | None = None,
        voice_auth_check: Callable[[], tuple[bool, str]] | None = None,
        audit_logger: AuditLogger | None = None,
        events: Any | None = None,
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
        self.emergency_stop_check = emergency_stop_check
        self.safe_mode_check = safe_mode_check
        self.voice_auth_check = voice_auth_check
        self.audit_logger = audit_logger or AuditLogger()
        self.events = events
        self._pending_actions: dict[str, Action] = {}

    def is_emergency_stopped(self) -> bool:
        return bool(
            self.emergency_stop_check
            and self.emergency_stop_check()
        )

    def is_safe_mode(self) -> bool:
        return bool(
            self.safe_mode_check
            and self.safe_mode_check()
        )

    def _voice_auth_denial(self) -> str | None:
        if self.voice_auth_check is None:
            return None
        allowed, reason = self.voice_auth_check()
        if allowed:
            return None
        return reason or "Voice authentication failed. Protected actions require voice verification or PIN fallback."

    def _emit(self, event_name: str, data: dict[str, Any]) -> None:
        if self.events is not None:
            self.events.publish(
                NiraEvent(name=event_name, data=data)
            )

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
            result = tool.execute(arguments)
        except Exception as error:
            result = ToolResult(
                success=False,
                tool_name=tool_name,
                error=str(error),
            )

        self.audit_logger.log(
            event_type="tool.executed",
            component="ToolExecutor",
            risk_level=getattr(tool, "risk_level", "unknown"),
            data={
                "tool_name": tool_name,
                "arguments": arguments,
                "success": result.success,
                "verified": result.verified,
                "error": result.error,
            },
        )

        return result

    def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any] | None = None,
    ) -> ToolResult:
        arguments = arguments or {}

        if self.is_emergency_stopped():
            self.audit_logger.log(
                event_type=SECURITY_EMERGENCY_BLOCKED,
                component="ToolExecutor",
                risk_level="critical",
                data={
                    "tool_name": tool_name,
                    "arguments": arguments,
                },
            )
            self._emit(
                SECURITY_EMERGENCY_BLOCKED,
                {"tool_name": tool_name},
            )

            return ToolResult(
                success=False,
                tool_name=tool_name,
                error="Execution blocked: emergency stop is active.",
                data={
                    "authorization_status": "emergency_stop_blocked"
                },
            )

        tool = self.registry.get(tool_name)

        if tool is None:
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=f"Unknown tool: {tool_name}",
            )

        risk_level = str(getattr(tool, "risk_level", "safe")).lower()
        if self.is_safe_mode() and risk_level != "safe":
            self.audit_logger.log(
                event_type="security.safe_mode_blocked",
                component="ToolExecutor",
                risk_level=risk_level,
                data={"tool_name": tool_name, "arguments": arguments},
            )
            return ToolResult(
                success=False,
                tool_name=tool_name,
                error="Execution blocked: safe mode is active (only safe tools are permitted).",
                data={"authorization_status": "safe_mode_blocked"},
            )

        if risk_level != "safe":
            voice_reason = self._voice_auth_denial()
            if voice_reason is not None:
                self.audit_logger.log(
                    event_type=SECURITY_DENIED,
                    component="ToolExecutor",
                    risk_level=risk_level,
                    data={
                        "tool_name": tool_name,
                        "reason": voice_reason,
                        "arguments": arguments,
                    },
                )
                self._emit(
                    SECURITY_DENIED,
                    {"tool_name": tool_name, "reason": voice_reason},
                )
                return ToolResult(
                    success=False,
                    tool_name=tool_name,
                    error=voice_reason,
                    data={"authorization_status": "voice_auth_failed"},
                )

        decision = self.authorization.authorize(tool)

        if decision.requires_confirmation:
            request = self.approval_manager.request(
                tool_name=tool_name,
                arguments=arguments,
                reason=decision.reason,
            )

            self.audit_logger.log(
                event_type=SECURITY_APPROVAL_REQUESTED,
                component="ToolExecutor",
                risk_level=getattr(tool, "risk_level", "sensitive"),
                data={
                    "tool_name": tool_name,
                    "request_id": request.request_id,
                    "arguments": arguments,
                },
            )

            self._emit(
                SECURITY_APPROVAL_REQUESTED,
                {
                    "tool_name": tool_name,
                    "request_id": request.request_id,
                },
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

        if not decision.allowed:
            self.audit_logger.log(
                event_type=SECURITY_DENIED,
                component="ToolExecutor",
                risk_level=getattr(tool, "risk_level", "unknown"),
                data={
                    "tool_name": tool_name,
                    "reason": decision.reason,
                    "arguments": arguments,
                },
            )

            self._emit(
                SECURITY_DENIED,
                {
                    "tool_name": tool_name,
                    "reason": decision.reason,
                },
            )

            return ToolResult(
                success=False,
                tool_name=tool_name,
                error=decision.reason,
                data={"authorization_status": "denied"},
            )

        self.audit_logger.log(
            event_type=SECURITY_AUTHORIZED,
            component="ToolExecutor",
            risk_level=getattr(tool, "risk_level", "safe"),
            data={
                "tool_name": tool_name,
                "arguments": arguments,
            },
        )

        self._emit(
            SECURITY_AUTHORIZED,
            {"tool_name": tool_name},
        )

        return self._run_tool(tool_name, arguments)

    def execute_approved(self, request_id: str) -> ToolResult:
        if self.is_emergency_stopped():
            self.audit_logger.log(
                event_type=SECURITY_EMERGENCY_BLOCKED,
                component="ToolExecutor",
                risk_level="critical",
                data={"request_id": request_id},
            )

            self._emit(
                SECURITY_EMERGENCY_BLOCKED,
                {"request_id": request_id},
            )

            return ToolResult(
                success=False,
                tool_name="approval",
                error="Execution blocked: emergency stop is active.",
                data={
                    "authorization_status": "emergency_stop_blocked"
                },
            )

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

        risk_level = str(getattr(tool, "risk_level", "safe")).lower()
        if risk_level != "safe":
            voice_reason = self._voice_auth_denial()
            if voice_reason is not None:
                return ToolResult(
                    success=False,
                    tool_name=request.tool_name,
                    error=voice_reason,
                    data={"authorization_status": "voice_auth_failed"},
                )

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

        action = self._pending_actions.get(request_id)

        if result.success and result.verified:
            self.approval_manager.mark_executed(request_id)

            action = self._pending_actions.pop(
                request_id,
                None,
            )

            if action is not None:
                action.mark_completed()

        elif action is not None:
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

        elif result.success and result.verified:
            action.mark_completed()

        else:
            action.mark_failed()

        return result
