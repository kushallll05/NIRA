
import pytest

from cognition.openai_model import OpenAIModel


def test_openai_model_requires_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIModel()


def test_openai_model_reads_api_key_from_environment(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    model = OpenAIModel()

    assert model.api_key == "test-key"
    assert model.model_name == "gpt-4.1-mini"


def test_openai_model_accepts_explicit_api_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    model = OpenAIModel(api_key="test-key")

    assert model.api_key == "test-key"
