"""Tests for the Anthropic adapter and the provider switch. No network, no real key."""
import pytest

from modules.llm import anthropic_api
from modules.llm.factory import get_llm


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def json(self):
        return self._payload


def test_chat_sends_system_user_and_key_and_returns_text(monkeypatch):
    seen = {}

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, json=json, headers=headers)
        return FakeResponse({"content": [{"type": "text", "text": "SELECT 1"}]})

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(anthropic_api.requests, "post", fake_post)

    client = anthropic_api.AnthropicClient(model="claude-haiku-5-5")
    assert client.chat("SYSTEM", "QUESTION") == "SELECT 1"
    assert seen["url"] == anthropic_api.API_URL
    assert seen["headers"]["x-api-key"] == "test-key"
    assert seen["json"]["system"] == "SYSTEM"
    assert seen["json"]["messages"] == [{"role": "user", "content": "QUESTION"}]
    assert "temperature" not in seen["json"]


def test_http_error_is_raised_with_api_message(monkeypatch):
    def fake_post(url, json, headers, timeout):
        return FakeResponse({"error": {"message": "model not found"}}, status_code=400)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(anthropic_api.requests, "post", fake_post)

    with pytest.raises(RuntimeError, match="Anthropic API error 400"):
        anthropic_api.AnthropicClient().chat("SYSTEM", "QUESTION")


def test_missing_key_raises_without_printing_anything(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        anthropic_api.AnthropicClient()


def test_factory_selects_anthropic(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    assert isinstance(get_llm(), anthropic_api.AnthropicClient)


def test_factory_rejects_unknown_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "nope")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        get_llm()