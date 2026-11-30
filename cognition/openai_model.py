
import os

import requests

from cognition.model import LanguageModel, is_vision_model_name


class OpenAIModel(LanguageModel):
    """OpenAI API implementation of Nira's language model."""

    def __init__(
        self,
        model_name: str = "gpt-4.1-mini",
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 120.0,
        vision_capable: bool | None = None,
    ) -> None:
        self.model_name = model_name
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.supports_vision = (
            bool(vision_capable)
            if vision_capable is not None
            else is_vision_model_name(model_name)
        )

        if not self.api_key:
            raise ValueError(
                "Missing API key. Set the OPENAI_API_KEY environment variable."
            )

    def _post_chat(self, messages: list[dict]) -> str:
        try:
            response = requests.post(
                f"{self.base_url}/chat/completions",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model_name,
                    "messages": messages,
                    "stream": False,
                },
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()

        except requests.RequestException as exc:
            raise RuntimeError(
                f"OpenAI API request failed: {exc}"
            ) from exc

        except ValueError as exc:
            raise RuntimeError(
                "OpenAI API returned invalid JSON."
            ) from exc

        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise RuntimeError(
                "OpenAI API response did not contain message content."
            ) from exc

        if not isinstance(content, str):
            raise RuntimeError(
                "OpenAI API returned non-text message content."
            )

        return content

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        messages = []

        if system_prompt is not None:
            messages.append({
                "role": "system",
                "content": system_prompt,
            })

        messages.append({
            "role": "user",
            "content": prompt,
        })

        return self._post_chat(messages)

    def generate_with_images(
        self,
        prompt: str,
        images_b64: list[str] | tuple[str, ...],
        system_prompt: str | None = None,
    ) -> str:
        """Generate a multimodal response with base64 images using OpenAI image_url blocks."""
        cleaned = [str(img or "").strip() for img in images_b64 if str(img or "").strip()]
        if not cleaned:
            raise ValueError("At least one non-empty base64 image is required.")

        content_blocks: list[dict] = [{"type": "text", "text": prompt}]
        for img in cleaned:
            url = img if img.startswith("data:") else f"data:image/png;base64,{img}"
            content_blocks.append({"type": "image_url", "image_url": {"url": url}})

        messages: list[dict] = []
        if system_prompt is not None:
            messages.append({
                "role": "system",
                "content": system_prompt,
            })
        messages.append({
            "role": "user",
            "content": content_blocks,
        })
        return self._post_chat(messages)
