"""AI router: request shapes for Groq and Gemini, fallback, and personal-data routing."""

import json

import httpx2 as httpx
import pytest

from app.ai.llm import GeminiProvider, GroqProvider, LLMError, LLMRouter, build_router
from app.config import Settings
from tests.fakes import FakeProvider


def _client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_groq_request_and_json_reply() -> None:
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"ok": 1}'}}]})

    p = GroqProvider("key123", "model-x", _client(handler))
    assert p.complete_json("sys", "hi") == {"ok": 1}
    assert seen["url"].endswith("/openai/v1/chat/completions")
    assert seen["auth"] == "Bearer key123"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["messages"][0] == {"role": "system", "content": "sys"}


def test_gemini_request_and_fenced_json_reply() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "models/gem-1:generateContent" in str(request.url)
        assert request.headers["x-goog-api-key"] == "g-key"
        body = json.loads(request.content)
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        text = '```json\n{"ok": 2}\n```'
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    assert GeminiProvider("g-key", "gem-1", _client(handler)).complete_json("s", "u") == {"ok": 2}


def test_rate_limited_provider_falls_back_to_next() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "groq" in str(request.url):
            return httpx.Response(429, json={"error": "rate limited"})
        return httpx.Response(
            200, json={"candidates": [{"content": {"parts": [{"text": '{"from": "gemini"}'}]}}]}
        )

    client = _client(handler)
    router = LLMRouter([GroqProvider("k", "m", client), GeminiProvider("k", "m", client)])
    assert router.complete_json("s", "u", personal_data=False) == {"from": "gemini"}


def test_personal_data_never_goes_to_gemini() -> None:
    gemini = FakeProvider(reply={"x": 1}, name="gemini", personal_data_ok=False)
    router = LLMRouter([gemini])
    with pytest.raises(LLMError, match="No AI provider"):
        router.complete_json("s", "resume text", personal_data=True)
    assert gemini.calls == []


def test_all_failing_raises() -> None:
    router = LLMRouter([FakeProvider(reply=ValueError("bad json"))])
    with pytest.raises(LLMError, match="All AI providers failed"):
        router.complete_json("s", "u", personal_data=False)


def test_build_router_uses_only_configured_keys() -> None:
    assert build_router(Settings(groq_api_key=None, gemini_api_key=None)).available is False
    r = build_router(Settings(groq_api_key="a", gemini_api_key="b"))
    assert [p.name for p in r.providers] == ["groq", "gemini"]
