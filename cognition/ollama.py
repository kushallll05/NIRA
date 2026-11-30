
import requests
import time
from cognition.model import LanguageModel, is_vision_model_name
import json

class OllamaModel(LanguageModel):
    """Ollama-backed implementation of Nira's language model."""

    _STOP_TOKENS = [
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
    ]

    def __init__(
        self,
        model_name: str = "nchapman/dolphin3.0-llama3:3b",
        base_url: str = "http://127.0.0.1:11434",
        timeout: float = 120.0,
        vision_capable: bool | None = None,
    ) -> None:
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.supports_vision = (
            bool(vision_capable)
            if vision_capable is not None
            else is_vision_model_name(model_name)
        )

    @staticmethod
    def _clean_image_b64(img_b64: str) -> str:
        text = str(img_b64 or "").strip()
        if text.startswith("data:") and ";base64," in text:
            text = text.split(";base64,", 1)[1].strip()
        return text

    def _build_generate_payload(
        self,
        prompt: str,
        system_prompt: str | None = None,
        stream: bool = False,
        images: list[str] | tuple[str, ...] | None = None,
        model_name: str | None = None,
    ) -> dict:
        payload: dict = {
            "model": model_name or self.model_name,
            "prompt": prompt,
            "stream": stream,
            "keep_alive": "10m",
            "options": {
                "num_predict": 256,
                "num_ctx": 2048,
                "temperature": 0.6,
                "top_k": 20,
                "top_p": 0.8,
                "stop": list(self._STOP_TOKENS),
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
        if images:
            cleaned = [self._clean_image_b64(img) for img in images if str(img or "").strip()]
            if cleaned:
                payload["images"] = cleaned
        return payload

    def list_models(self, timeout: float = 2.0) -> list[str]:
        """Query locally available Ollama models via /api/tags without failing when offline."""
        try:
            response = requests.get(
                f"{self.base_url}/api/tags",
                timeout=timeout,
            )
            response.raise_for_status()
            data = response.json()
            models = data.get("models", [])
            if not isinstance(models, list):
                return []
            return [
                str(item["name"])
                for item in models
                if isinstance(item, dict) and item.get("name")
            ]
        except Exception:
            return []

    def generate_with_images(
        self,
        prompt: str,
        images_b64: list[str] | tuple[str, ...],
        system_prompt: str | None = None,
        model_name: str | None = None,
    ) -> str:
        """Generate a multimodal response from base64-encoded PNG/JPEG image payloads."""
        cleaned = [self._clean_image_b64(img) for img in images_b64 if str(img or "").strip()]
        if not cleaned:
            raise ValueError("At least one non-empty base64 image is required.")
        payload = self._build_generate_payload(
            prompt=prompt,
            system_prompt=system_prompt,
            stream=False,
            images=cleaned,
            model_name=model_name,
        )
        return self._post_generate(payload)

    def _post_generate(self, payload: dict) -> str:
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

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        payload = self._build_generate_payload(
            prompt=prompt,
            system_prompt=system_prompt,
            stream=False,
        )
        return self._post_generate(payload)

    def generate_stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ):
        payload = self._build_generate_payload(
            prompt=prompt,
            system_prompt=system_prompt,
            stream=True,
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
