"""Selects the LLM adapter: 'local' (Ollama), 'huggingface' or 'anthropic'.

The default comes from LLM_PROVIDER in .env. The API can pass a provider per question,
but only the names in PROVIDERS are accepted.
"""
import os

PROVIDERS = ("local", "huggingface", "anthropic")


def resolve_provider(provider: str | None = None) -> str:
    """Return the provider name. None means LLM_PROVIDER from .env (default 'local')."""
    name = (provider or os.getenv("LLM_PROVIDER", "local")).lower()
    if name not in PROVIDERS:
        raise ValueError(
            f"Unknown LLM_PROVIDER: {name!r} (use 'local', 'huggingface' or 'anthropic')"
        )
    return name


def get_llm(provider: str | None = None):
    """Return the adapter for `provider`, or for LLM_PROVIDER from .env if None."""
    name = resolve_provider(provider)
    if name == "huggingface":
        from modules.llm.hf_api import HFClient
        return HFClient()
    if name == "local":
        from modules.llm.local import OllamaClient
        return OllamaClient()
    from modules.llm.anthropic_api import AnthropicClient
    return AnthropicClient()