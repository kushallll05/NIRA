from abc import ABC, abstractmethod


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