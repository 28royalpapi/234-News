from __future__ import annotations

import os

import httpx


class LocalLLMUnavailable(RuntimeError):
    pass


class OllamaProvider:
    """Local-only model adapter. No commercial provider is called by this module."""

    def __init__(self, base_url: str | None = None, model: str | None = None):
        self.base_url = (base_url or os.getenv("OLLAMA_BASE_URL", "")).rstrip("/")
        self.model = model or os.getenv("OLLAMA_MODEL", "")

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.model)

    async def generate_json(self, system_prompt: str, user_prompt: str) -> dict:
        if not self.configured:
            raise LocalLLMUnavailable(
                "No local model configured. Set OLLAMA_BASE_URL and OLLAMA_MODEL; "
                "no paid AI provider is used as a fallback."
            )
        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                f"{self.base_url}/api/chat",
                json={
                    "model": self.model,
                    "stream": False,
                    "format": "json",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
            )
            response.raise_for_status()
            data = response.json()
            import json
            content = data.get("message", {}).get("content", "")
            parsed = json.loads(content)
            if not isinstance(parsed, dict):
                raise ValueError("Local model response must be a JSON object")
            return parsed
