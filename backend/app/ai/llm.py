"""Free-tier AI providers behind one interface, with fallback.

Groq (OpenAI-compatible) and Gemini both return JSON. Calls that carry personal data
(a resume) go only to providers marked `personal_data_ok`; see docs/ARCHITECTURE notes.
"""

import json
import logging
from dataclasses import dataclass
from typing import Any, Protocol

import httpx2 as httpx

log = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """No provider could answer."""


class Provider(Protocol):
    name: str
    personal_data_ok: bool

    def complete_json(self, system: str, user: str) -> dict[str, Any]: ...


def _parse_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = text[text.find("{") :]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


@dataclass
class GroqProvider:
    api_key: str
    model: str
    client: httpx.Client
    name: str = "groq"
    # Groq's terms say API inputs are not used to train models; check before changing.
    personal_data_ok: bool = True

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        res = self.client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={
                "model": self.model,
                "temperature": 0,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
        )
        res.raise_for_status()
        return _parse_json(res.json()["choices"][0]["message"]["content"])


@dataclass
class GeminiProvider:
    api_key: str
    model: str
    client: httpx.Client
    name: str = "gemini"
    # Gemini's free tier may use inputs to improve Google products: no personal data.
    personal_data_ok: bool = False

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        res = self.client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent",
            headers={"x-goog-api-key": self.api_key},
            json={
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {"temperature": 0, "responseMimeType": "application/json"},
            },
        )
        res.raise_for_status()
        parts = res.json()["candidates"][0]["content"]["parts"]
        return _parse_json("".join(p.get("text", "") for p in parts))


class LLMRouter:
    """Tries providers in order; moves on when one is rate-limited, down or returns bad JSON."""

    def __init__(self, providers: list[Provider]):
        self.providers = providers

    @property
    def available(self) -> bool:
        return bool(self.providers)

    def can_take_personal_data(self) -> bool:
        return any(p.personal_data_ok for p in self.providers)

    def complete_json(self, system: str, user: str, *, personal_data: bool) -> dict[str, Any]:
        candidates = [p for p in self.providers if p.personal_data_ok or not personal_data]
        if not candidates:
            raise LLMError("No AI provider is configured for this request.")
        errors = []
        for provider in candidates:
            try:
                return provider.complete_json(system, user)
            except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
                log.warning("AI provider %s failed: %s", provider.name, exc)
                errors.append(f"{provider.name}: {type(exc).__name__}")
        raise LLMError("All AI providers failed (" + ", ".join(errors) + ").")


def build_router(settings: Any, client: httpx.Client | None = None) -> LLMRouter:
    client = client or httpx.Client(timeout=60)
    providers: list[Provider] = []
    if settings.groq_api_key:
        providers.append(GroqProvider(settings.groq_api_key, settings.groq_model, client))
    if settings.gemini_api_key:
        providers.append(GeminiProvider(settings.gemini_api_key, settings.gemini_model, client))
    return LLMRouter(providers)
