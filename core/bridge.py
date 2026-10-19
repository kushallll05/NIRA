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
        print("TOOL RESULT:", result)

        return {
            "success": result.success,
            "result": (
                result.data.get("result", result.data)
                if result.success and isinstance(result.data, dict)
                else result.data if result.success else None
            ),
            "error": result.error,
        }

    def process_command_stream(self, user_prompt: str, on_token) -> dict:
        self.current_state = "thinking"

        try:
            response_text = self.core.chat_stream(user_prompt, on_token)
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