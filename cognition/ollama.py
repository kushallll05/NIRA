
import requests

from cognition.model import LanguageModel


class OllamaModel(LanguageModel):
    """Ollama-backed implementation of Nira's language model."""

    def __init__(
        self,
        model_name: str = "dolphin3:latest",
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
        }

        if system_prompt is not None:
            payload["system"] = system_prompt

        try:
            response = requests.post(
                f"{self.base_url}/api/generate",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()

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
