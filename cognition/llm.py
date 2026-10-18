import requests

class LocalLLMConnector:
    def __init__(self, model_name="dolphin3:latest"):
        self.model_name = model_name
        self.url = "http://localhost:11434/api/generate"

    def generate_response(self, prompt: str, system_prompt: str = "") -> str:
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "system": system_prompt,
            "stream": False
        }
        try:
            response = requests.post(self.url, json=payload, timeout=60)
            if response.status_code == 200:
                return response.json().get("response", "").strip()
            else:
                print(f"[Ollama Error {response.status_code}]: {response.text}")
                return f"Error: Ollama returned status {response.status_code}."
        except Exception as e:
            print(f"[Ollama Connection Exception]: {str(e)}")
            return "Error connecting to local Ollama instance."