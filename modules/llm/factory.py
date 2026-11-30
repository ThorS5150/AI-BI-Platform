"""Selects the LLM adapter from LLM_PROVIDER (.env): 'local' (Ollama), 'huggingface' or 'anthropic'."""
import os


def get_llm():
    provider = os.getenv("LLM_PROVIDER", "local").lower()
    if provider == "huggingface":
        from modules.llm.hf_api import HFClient
        return HFClient()
    if provider == "local":
        from modules.llm.local import OllamaClient
        return OllamaClient()
    if provider == "anthropic":
        from modules.llm.anthropic_api import AnthropicClient
        return AnthropicClient()
    raise ValueError(
        f"Unknown LLM_PROVIDER: {provider!r} (use 'local', 'huggingface' or 'anthropic')"
    )