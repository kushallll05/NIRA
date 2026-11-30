from abc import ABC, abstractmethod
import re

_VISION_NAME_RE = re.compile(
    r"(?:llava|bakllava|moondream|minicpm-?v|qwen[0-9.]*-?vl|llama[0-9.]*-?vision|"
    r"granite[0-9.]*-?vision|pixtral|internvl|cogvlm|yi-vl|gemma3|\bvision\b|"
    r"gpt-4o|gpt-4\.1|gpt-4-turbo|gpt-4-vision|gpt-5|claude-3|claude-sonnet-4|claude-opus-4)",
    re.IGNORECASE,
)


def is_vision_model_name(model_name: str | None) -> bool:
    """Heuristically check whether a model identifier supports image inputs."""
    text = str(model_name or "").strip()
    if not text:
        return False
    return bool(_VISION_NAME_RE.search(text))


class LanguageModel(ABC):
    """
    Common interface for Nira's language model.

    The Cognitive Core depends on this interface rather than
    depending directly on Ollama.
    """

    @abstractmethod
    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        """Generate a response from the language model."""
        raise NotImplementedError