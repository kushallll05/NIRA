from cognition.llm import LocalLLMConnector
from tools.crypto_security import CryptoSecurityToolkit


class NiraCoreBridge:
    def __init__(self):
        self.llm = LocalLLMConnector()
        self.crypto_toolkit = CryptoSecurityToolkit()
        self.current_state = "idle"

    def process_command(self, user_prompt: str) -> dict:
        """Processes user input, switches orb state to thinking, and calls local LLM."""
        self.current_state = "thinking"
        
        system_prompt = (
            "You are NIRA, an advanced autonomous desktop AI assistant. "
            "You are direct, concise, and focused on security, coding, and problem-solving."
        )

        response = self.llm.generate_response(prompt=user_prompt, system_prompt=system_prompt)
        
        self.current_state = "speaking"
        return {
            "state": self.current_state,
            "response": response
        }

    def execute_tool(self, tool_name: str, **kwargs):
        """Executes cryptography and security tools with state tracking."""
        self.current_state = "executing"
        try:
            if hasattr(self.crypto_toolkit, tool_name):
                func = getattr(self.crypto_toolkit, tool_name)
                result = func(**kwargs)
                self.current_state = "speaking"
                return {"success": True, "result": result}
            else:
                self.current_state = "error"
                return {"success": False, "error": f"Tool not found: {tool_name}"}
        except Exception as e:
            self.current_state = "error"
            return {"success": False, "error": str(e)}