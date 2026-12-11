from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Protocol

import httpx

from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL


class StructuredLLMProvider(Protocol):
    """Provider contract used by research and rundown generation."""

    name: str
    model: str

    async def complete_json(
        self,
        client: httpx.AsyncClient,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        ...


@dataclass(frozen=True)
class OllamaStructuredProvider:
    """Self-hosted Ollama adapter; no commercial API key or endpoint is required."""

    base_url: str
    model: str
    name: str = "ollama"

    async def complete_json(
        self,
        client: httpx.AsyncClient,
        messages: list[dict[str, str]],
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        response = await client.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": messages,
                "stream": False,
                "format": "json",
                "options": {"temperature": temperature},
                "keep_alive": "5m",
            },
        )
        response.raise_for_status()
        payload = response.json()
        content = payload.get("message", {}).get("content", "")
        parsed = json.loads(content)
        if not isinstance(parsed, dict):
            raise ValueError("Structured model response must be a JSON object")
        return parsed


def get_structured_provider() -> StructuredLLMProvider | None:
    """Resolve the configured local provider; return None when AI is intentionally disabled."""
    if not OLLAMA_MODEL:
        return None
    return OllamaStructuredProvider(
        base_url=OLLAMA_BASE_URL,
        model=OLLAMA_MODEL,
    )
