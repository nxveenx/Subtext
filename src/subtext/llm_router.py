"""Provider-agnostic chat client with automatic fallback.

Works with any OpenAI-compatible /chat/completions endpoint, which covers most
free-tier providers (Groq, Gemini's compat endpoint, OpenRouter, Cerebras,
Mistral, Ollama, and others). Providers are tried in order; rate-limited or
failing ones are put on a cooldown and skipped.
"""
from __future__ import annotations

import time
from typing import Callable

import httpx

from .config import ProviderConfig


class RouterError(RuntimeError):
    pass


class LLMRouter:
    def __init__(
        self,
        providers: list[ProviderConfig],
        client: httpx.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        default_cooldown: float = 60.0,
    ):
        self.providers = providers
        self.client = client or httpx.Client()
        self.clock = clock
        self.default_cooldown = default_cooldown
        self._cooldown_until: dict[str, float] = {}
        self._dead: dict[str, str] = {}

    def _cool(self, name: str, seconds: float) -> None:
        self._cooldown_until[name] = self.clock() + seconds

    def chat(
        self,
        messages: list[dict],
        temperature: float = 0.3,
        max_tokens: int = 2000,
    ) -> tuple[str, str]:
        """Return (text, provider_name). Raises RouterError if every provider fails."""
        errors: list[str] = []
        for p in self.providers:
            if not p.usable:
                errors.append(f"{p.name}: skipped, {p.api_key_env} not set")
                continue
            if p.name in self._dead:
                errors.append(f"{p.name}: disabled ({self._dead[p.name]})")
                continue
            if self._cooldown_until.get(p.name, 0) > self.clock():
                errors.append(f"{p.name}: cooling down")
                continue

            headers = {"Content-Type": "application/json"}
            if p.api_key:
                headers["Authorization"] = f"Bearer {p.api_key}"
            body = {
                "model": p.model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
            }
            url = p.base_url.rstrip("/") + "/chat/completions"

            try:
                r = self.client.post(url, headers=headers, json=body, timeout=p.timeout)
            except httpx.HTTPError as e:
                self._cool(p.name, self.default_cooldown)
                errors.append(f"{p.name}: network error {type(e).__name__}")
                continue

            if r.status_code == 429 or r.status_code >= 500:
                retry = r.headers.get("retry-after", "")
                wait = float(retry) if retry.replace(".", "", 1).isdigit() else self.default_cooldown
                self._cool(p.name, wait)
                errors.append(f"{p.name}: HTTP {r.status_code}, retry in {wait:.0f}s")
                continue
            if r.status_code in (401, 403):
                self._dead[p.name] = f"HTTP {r.status_code}, check the API key"
                errors.append(f"{p.name}: {self._dead[p.name]}")
                continue
            if r.status_code >= 400:
                # Usually a retired model name or unsupported parameter.
                self._dead[p.name] = f"HTTP {r.status_code}, check model name"
                errors.append(f"{p.name}: {self._dead[p.name]}")
                continue

            try:
                text = r.json()["choices"][0]["message"]["content"]
            except (ValueError, KeyError, IndexError, TypeError):
                self._cool(p.name, self.default_cooldown)
                errors.append(f"{p.name}: unexpected response shape")
                continue
            if not text or not text.strip():
                self._cool(p.name, self.default_cooldown)
                errors.append(f"{p.name}: empty reply")
                continue
            return text, p.name

        raise RouterError("All providers failed:\n  " + "\n  ".join(errors))
