
import pytest

from cognition.model import LanguageModel
from cognition.model_manager import ModelManager


class FakeModel(LanguageModel):
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = 0

    def generate(self, prompt, system_prompt=None):
        self.calls += 1

        if self.error:
            raise self.error

        return self.result


class StreamingFakeModel(FakeModel):
    def __init__(self, chunks=None, stream_error=None, result=None, error=None):
        super().__init__(result=result, error=error)
        self.chunks = chunks or []
        self.stream_error = stream_error
        self.stream_calls = 0

    def generate_stream(self, prompt, system_prompt=None):
        self.stream_calls += 1

        if self.error:
            raise self.error

        for chunk in self.chunks:
            yield chunk

        if self.stream_error:
            raise self.stream_error


def test_local_mode_uses_local_model():
    local = FakeModel(result="local response")
    external = FakeModel(result="external response")

    manager = ModelManager(local, external, mode="local")

    assert manager.generate("hello") == "local response"
    assert local.calls == 1
    assert external.calls == 0


def test_auto_mode_falls_back_to_external():
    local = FakeModel(error=RuntimeError("offline"))
    external = FakeModel(result="external response")

    manager = ModelManager(local, external, mode="auto")

    assert manager.generate("hello") == "external response"
    assert local.calls == 1
    assert external.calls == 1


def test_auto_mode_raises_when_fallback_disabled():
    local = FakeModel(error=RuntimeError("offline"))
    external = FakeModel(result="external response")

    manager = ModelManager(
        local,
        external,
        mode="auto",
        fallback_enabled=False,
    )

    with pytest.raises(RuntimeError, match="offline"):
        manager.generate("hello")

    assert external.calls == 0


def test_external_mode_requires_external_model():
    with pytest.raises(ValueError):
        ModelManager(FakeModel(), mode="external")


def test_invalid_mode_is_rejected():
    with pytest.raises(ValueError):
        ModelManager(FakeModel(), mode="invalid")


def test_auto_mode_uses_local_when_successful():
    local = FakeModel(result="local response")
    external = FakeModel(result="external response")

    manager = ModelManager(
        local_model=local,
        external_model=external,
        mode="auto",
    )

    assert manager.generate("hello") == "local response"
    assert local.calls == 1
    assert external.calls == 0


def test_auto_mode_does_not_fallback_on_programming_error():
    local = FakeModel(error=ValueError("programming error"))
    external = FakeModel(result="external response")

    manager = ModelManager(
        local_model=local,
        external_model=external,
        mode="auto",
    )

    with pytest.raises(ValueError, match="programming error"):
        manager.generate("hello")

    assert external.calls == 0


def test_external_mode_uses_external_model():
    local = FakeModel(result="local response")
    external = FakeModel(result="external response")

    manager = ModelManager(
        local_model=local,
        external_model=external,
        mode="external",
    )

    assert manager.generate("hello") == "external response"
    assert local.calls == 0
    assert external.calls == 1


def test_streaming_falls_back_if_local_fails_before_output():
    local = StreamingFakeModel(
        stream_error=RuntimeError("offline")
    )
    external = FakeModel(result="external response")

    manager = ModelManager(
        local_model=local,
        external_model=external,
        mode="auto",
    )

    assert list(manager.generate_stream("hello")) == [
        "external response"
    ]
    assert local.stream_calls == 1
    assert external.calls == 1


def test_streaming_does_not_fallback_after_partial_output():
    local = StreamingFakeModel(
        chunks=["First part. "],
        stream_error=RuntimeError("connection lost"),
    )
    external = FakeModel(result="second answer")

    manager = ModelManager(
        local_model=local,
        external_model=external,
        mode="auto",
    )

    stream = manager.generate_stream("hello")
    assert next(stream) == "First part. "

    with pytest.raises(RuntimeError, match="connection lost"):
        next(stream)

    assert external.calls == 0


def test_streaming_success_does_not_use_fallback():
    local = StreamingFakeModel(
        chunks=["Hello", " there."]
    )
    external = FakeModel(result="external response")

    manager = ModelManager(
        local_model=local,
        external_model=external,
        mode="auto",
    )

    assert list(manager.generate_stream("hello")) == [
        "Hello",
        " there.",
    ]
    assert local.stream_calls == 1
    assert external.calls == 0
