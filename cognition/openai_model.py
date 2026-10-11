
import os

import requests

from cognition.model import LanguageModel


class OpenAIModel(LanguageModel):
    """OpenAI API implementation of Nira's language model."""

    def __init__(
        self,
        model_name: str = "gpt-4.1-mini",
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 120.0,
    ) -> None:
        self.model_name = model_name
        self.api_key = api_key or os.getenv("OPENAI_API_KEY")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

        if not self.api_key:
            raise ValueError(
                "Missing API key. Set the OPENAI_API_KEY environment variable."
            )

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
