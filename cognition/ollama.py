
import requests
import time
from cognition.model import LanguageModel
import json

class OllamaModel(LanguageModel):
    """Ollama-backed implementation of Nira's language model."""

    def __init__(
        self,
        model_name: str = "nchapman/dolphin3.0-llama3:3b",
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 120.0,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "num_predict": 256,
                "num_ctx": 2048,
                "temperature": 0.6,
                "top_k": 20,
                "top_p": 0.8,
                "stop": [
                    "\nuser:",
                    "\nUser:",
                    "\nYOU /",
                    "\nYOU:",
                    "\nassistant:",
                    "\nAssistant:",
                    "\nNira:",
                    "\nNIRA:",
                    "<|eot_id|>",
                    "<|im_end|>",
                    "<|end_of_text|>",
                ],
            }
        }

        if system_prompt is not None:
            payload["system"] = (
                (system_prompt + "\n\n") if system_prompt else ""
            ) + (
                "Be concise and follow the user's requested format exactly. "
                "For code-only requests, output code only. "
                "Do not add explanations or comments unless requested."
            )
        try:
            start_time = time.perf_counter()

            response = requests.post(
                
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            print(
        f"[Nira] Ollama request took "
        f"{time.perf_counter() - start_time:.2f}s"
)

        except requests.RequestException as exc:
            raise RuntimeError(
                f"Ollama request failed: {exc}"
            ) from exc

        except ValueError as exc:
            raise RuntimeError(
                "Ollama returned invalid JSON."
            ) from exc

        result = data.get("response")

        if not isinstance(result, str):
            raise RuntimeError(
                "Ollama response did not contain a valid 'response' field."
            )

        return result

    def generate_stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ):
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": True,
            "keep_alive": "10m",
            "options": {
                "num_predict": 256,
                "num_ctx": 2048,
                "temperature": 0.6,
                "top_k": 20,
                "top_p": 0.8,
                "stop": [
                    "\nuser:",
                    "\nUser:",
                    "\nYOU /",
                    "\nYOU:",
                    "\nassistant:",
                    "\nAssistant:",
                    "\nNira:",
                    "\nNIRA:",
                    "<|eot_id|>",
                    "<|im_end|>",
                    "<|end_of_text|>",
                ],
            },
        }

        if system_prompt is not None:
            payload["system"] = (
                (system_prompt + "\n\n") if system_prompt else ""
            ) + (
                "Be concise and follow the user's requested format exactly. "
                "For code-only requests, output code only. "
                "Do not add explanations or comments unless requested."
            )

        try:
            with requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.timeout,
                stream=True,
            ) as response:
                response.raise_for_status()

                for line in response.iter_lines(decode_unicode=True):
                    if not line:
                        continue

                    data = json.loads(line)
                    token = data.get("response", "")

                    if token:
                        yield token

                    if data.get("done", False):
                        break

        except requests.RequestException as exc:
            raise RuntimeError(
                f"Ollama streaming request failed: {exc}"
            ) from exc
        except (ValueError, json.JSONDecodeError) as exc:
            raise RuntimeError(
                "Ollama returned invalid streaming data."
            ) from exc
