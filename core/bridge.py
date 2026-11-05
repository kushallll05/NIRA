
from core.nira import NiraCore


class NiraCoreBridge:
    def __init__(self, core: NiraCore | None = None):
        self.core = core or NiraCore()
        self.current_state = "idle"

    def start(self) -> None:
        self.core.start()

    def stop(self) -> None:
        self.current_state = "idle"
        self.core.stop()

    def process_command(self, user_prompt: str) -> dict:
        self.current_state = "thinking"

        try:
            response_text = self.core.chat(user_prompt)
            self.current_state = "speaking"

            return {
                "state": self.current_state,
                "response": response_text,
            }

        except Exception as exc:
            self.current_state = "idle"

            return {
                "state": self.current_state,
                "response": f"Nira encountered an error: {exc}",
            }

    def execute_tool(
        self,
        tool_name: str,
        data: str | None = None,
        algorithm: str = "sha256",
    ) -> dict:
        arguments = {
            "data": data,
            "algorithm": algorithm,
        }

        result = self.core.tool_executor.execute(
            tool_name=tool_name,
            arguments=arguments,
        )

        return {
            "success": result.success,
            "result": (
                result.data.get("result", result.data)
                if result.success and isinstance(result.data, dict)
                else result.data if result.success else None
            ),
            "error": result.error,
        }

    def process_command_stream(
        self,
        user_prompt: str,
        on_token,
    ) -> dict:
        self.current_state = "thinking"

        try:
            response_text = self.core.chat_stream(
                user_prompt,
                on_token,
            )

            self.current_state = "speaking"

            return {
                "state": self.current_state,
                "response": response_text,
            }

        except Exception as exc:
            self.current_state = "idle"

            return {
                "state": self.current_state,
                "response": f"Nira encountered an error: {exc}",
            }

    def get_conversation_history(self) -> list:
        if hasattr(self.core, "conversation") and self.core.conversation:
            return self.core.conversation.get_messages()
        return []

    def get_pending_approvals(self) -> list[dict]:
        requests = self.core.get_pending_approvals()

        return [
            {
                "request_id": request.request_id,
                "tool_name": request.tool_name,
                "arguments": request.arguments,
                "reason": request.reason,
                "status": request.status.value,
            }
            for request in requests
        ]

    def approve_action(self, request_id: str) -> dict:
        try:
            result = self.core.approve_action(request_id)

            is_plan_result = hasattr(
                result,
                "waiting_for_approval",
            )

            tool_result = (
                getattr(result, "last_result", None)
                if is_plan_result
                else result
            )

            success = getattr(result, "success", False)

            error = getattr(tool_result, "error", None)

            if not success and not error and is_plan_result:
                errors = getattr(result, "errors", [])
                error = (
                    "; ".join(errors)
                    if errors
                    else "Action did not complete."
                )

            return {
                "success": success,
                "message": getattr(tool_result, "message", ""),
                "error": error,
                "waiting_for_approval": getattr(
                    result,
                    "waiting_for_approval",
                    False,
                ),
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }

    def reject_action(self, request_id: str) -> dict:
        try:
            self.core.reject_action(request_id)

            return {
                "success": True,
                "message": "Action rejected.",
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
            }
