
import logging

from cognition.model import LanguageModel

logger = logging.getLogger(__name__)


class ModelManager(LanguageModel):
    """Routes requests between local and external language models."""

    VALID_MODES = {"local", "external", "auto"}

    def __init__(
        self,
        local_model: LanguageModel,
        external_model: LanguageModel | None = None,
        mode: str = "local",
        fallback_enabled: bool = True,
    ) -> None:
        if mode not in self.VALID_MODES:
            raise ValueError(
                f"Invalid model mode: {mode}. "
                f"Choose from {sorted(self.VALID_MODES)}."
            )

        if mode == "external" and external_model is None:
            raise ValueError(
                "External mode requires an external model."
            )

        self.local_model = local_model
        self.external_model = external_model
        self.mode = mode
        self.fallback_enabled = fallback_enabled

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        if self.mode == "local":
            return self.local_model.generate(prompt, system_prompt)

        if self.mode == "external":
            # Validated during initialization.
            assert self.external_model is not None
            return self.external_model.generate(prompt, system_prompt)

        try:
            return self.local_model.generate(prompt, system_prompt)
        except RuntimeError:
            if not self.fallback_enabled or self.external_model is None:
                raise

            logger.warning(
                "Local model failed. Attempting external fallback.",
                exc_info=True,
            )

            return self.external_model.generate(prompt, system_prompt)
