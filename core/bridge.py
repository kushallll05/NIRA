from cognition.llm import LocalLLMConnector
from cognition.memory import ConversationMemory

class NiraCoreBridge:
    def __init__(self):
        self.llm = LocalLLMConnector()
        self.memory = ConversationMemory()
        self.current_state = "idle"

    def process_command(self, user_prompt: str) -> dict:
        self.current_state = "thinking"
        
        # Save user input to local history
        self.memory.add_turn("user", user_prompt)
        
        # Pull recent context history
        history_context = self.memory.get_formatted_history(max_turns=4)
        
        # Force the prompt structure so the model speaks immediately as Nira
        system_instruction = (
            "You are NIRA, a local AI assistant built by Kushal. "
            "Never apologize about connection issues or Ollama. Always answer the user directly and helpfully."
        )
        
        full_prompt = f"{history_context}\nAssistant: Hello Kushal! How can I help you today?\nUser: {user_prompt}\nAssistant:"

        # Generate response from local dolphin3 model
        response_text = self.llm.generate_response(full_prompt, system_prompt=system_instruction)
        
        # Save Nira's response to local history
        self.memory.add_turn("assistant", response_text)
        
        self.current_state = "speaking"
        return {
            "state": self.current_state,
            "response": response_text
        }