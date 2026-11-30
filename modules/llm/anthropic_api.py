"""Adapter for the Anthropic Messages API. Used for comparison runs, not the default.

Reads ANTHROPIC_API_KEY and ANTHROPIC_MODEL from .env. The key is never printed or logged.
Only the system prompt and the user question are sent. No data rows.
"""
import os

import requests

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_MODEL = os.getenv("ANTHROPIC_MODEL", "claude-haiku-5-5")


class AnthropicClient:
    def __init__(self, model: str = DEFAULT_MODEL, timeout: int = 60):
        api_key = os.getenv("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set in .env")
        self.model = model
        self.timeout = timeout
        self._headers = {
            "x-api-key": api_key,
            "anthropic-version": API_VERSION,
            "content-type": "application/json",
        }

    def chat(self, system: str, user: str) -> str:
        payload = {
            "model": self.model,
            # No temperature: the API rejects it for current models (400, deprecated).
            # Room for optional thinking blocks before the answer text.
            "max_tokens": 1024,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        response = requests.post(API_URL, json=payload, headers=self._headers, timeout=self.timeout)
        if response.status_code >= 400:
            # The body names the problem (e.g. unknown model). It never contains the key.
            raise RuntimeError(f"Anthropic API error {response.status_code}: {response.text[:300]}")
        body = response.json()
        blocks = body.get("content", [])
        text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        if not text.strip():
            # Fail loudly: an empty answer would otherwise show up as "No SELECT" only.
            types = [b.get("type") for b in blocks]
            raise RuntimeError(
                f"Anthropic returned no text (stop_reason={body.get('stop_reason')}, blocks={types})"
            )
        return text