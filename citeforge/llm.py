"""Pluggable LLM client abstraction (offline mock default + optional OpenAI-compatible HTTP client)."""
from __future__ import annotations

import json
from typing import Any, Protocol

import requests

from citeforge.config import CiteForgeConfig


class LLMClient(Protocol):
    backend: str

    def generate_text(self, prompt: str, system: str = "", temperature: float = 0.2) -> str: ...


class MockLLMClient:
    """Deterministic zero-key LLM stub for local demos and CI testing."""

    backend = "mock"

    def generate_text(self, prompt: str, system: str = "", temperature: float = 0.2) -> str:
        first_line = next((ln.strip() for ln in prompt.splitlines() if ln.strip()), "Educational overview")
        return first_line[:180]


class OpenAICompatLLMClient:
    """Minimal OpenAI-compatible chat completions adapter (reads credentials exclusively from env)."""

    backend = "openai_compat"

    def __init__(self, api_key: str, base_url: str, model: str) -> None:
        if not api_key:
            raise ValueError("CITEFORGE_LLM_API_KEY must be set for openai_compat backend")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate_text(self, prompt: str, system: str = "", temperature: float = 0.2) -> str:
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = requests.post(
            f"{self.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "temperature": temperature,
                "messages": messages,
            },
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["choices"][0]["message"]["content"]).strip()


def build_llm_client(cfg: CiteForgeConfig, *, force_mock: bool = False) -> LLMClient:
    if force_mock or cfg.llm_backend == "mock" or not cfg.llm_api_key:
        return MockLLMClient()
    if cfg.llm_backend == "openai_compat":
        return OpenAICompatLLMClient(cfg.llm_api_key, cfg.llm_base_url, cfg.llm_model)
    return MockLLMClient()


def safe_parse_json(raw: str) -> dict[str, Any] | None:
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None
