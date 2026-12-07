"""Provider choice: explicit argument, .env default, unknown names. No network, no real key."""
import pytest

from modules.llm import factory
from modules.llm.anthropic_api import AnthropicClient


def test_explicit_provider_wins_over_env(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert isinstance(factory.get_llm("anthropic"), AnthropicClient)


def test_none_uses_env_default(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert factory.resolve_provider(None) == "anthropic"
    assert isinstance(factory.get_llm(), AnthropicClient)


def test_resolve_provider_is_case_insensitive(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    assert factory.resolve_provider("HuggingFace") == "huggingface"


def test_unknown_provider_argument_is_rejected():
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        factory.resolve_provider("gpt")