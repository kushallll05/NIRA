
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
        fallback_model: LanguageModel | None = None,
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
        self.fallback_model = fallback_model
        self.mode = mode
        self.fallback_enabled = fallback_enabled

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        if self.mode == "external":
            return self.external_model.generate(prompt, system_prompt)

        try:
            return self.local_model.generate(prompt, system_prompt)
        except RuntimeError:
            if not self.fallback_enabled:
                raise

            fallback = (
                self.fallback_model
                if self.mode == "local"
                else self.external_model
            )

            if fallback is None:
                raise

            logger.warning(
                "Primary model failed. Attempting fallback.",
                exc_info=True,
            )
            return fallback.generate(prompt, system_prompt)
        
    def generate_stream(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ):
        if self.mode == "external":
            yield from self._stream_or_generate(
                self.external_model, prompt, system_prompt
            )
            return

        emitted_any = False

        try:
            for chunk in self._stream_or_generate(
                self.local_model, prompt, system_prompt
            ):
                if chunk:
                    emitted_any = True
                yield chunk

        except RuntimeError:
            # Never start a second answer after part of the first
            # answer has already been sent to the UI.
            if emitted_any or not self.fallback_enabled:
                raise

            fallback = (
                self.fallback_model
                if self.mode == "local"
                else self.external_model
            )

            if fallback is None:
                raise

            logger.warning(
                "Primary model failed before producing output. "
                "Attempting fallback.",
                exc_info=True,
            )

            yield from self._stream_or_generate(
                fallback, prompt, system_prompt
            )

    @staticmethod
    def _stream_or_generate(model, prompt, system_prompt):
        if model is None:
            raise RuntimeError("No model is configured.")

        stream_method = getattr(model, "generate_stream", None)

        if callable(stream_method):
            yield from stream_method(prompt, system_prompt)
        else:
            yield model.generate(prompt, system_prompt)