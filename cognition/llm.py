import requests
import json


class LocalLLMConnector:
    def __init__(self, model_name: str = "dolphin3", base_url: str = "http://localhost:11434"):
        self.model_name = model_name
        self.base_url = base_url

    def generate_response(self, prompt: str, system_prompt: str = None) -> str:
        url = f"{self.base_url}/api/generate"
        
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": 0.7
            }
        }
        
        if system_prompt:
            payload["system"] = system_prompt

        try:
            response = requests.post(url, json=payload, timeout=60)
            response.raise_for_status()
            data = response.json()
            return data.get("response", "Error: No response generated.")
        except requests.exceptions.RequestException as e:
            return f"Error connecting to local Ollama instance: {e}"