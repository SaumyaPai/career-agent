"""Fake AI providers for tests."""

from dataclasses import dataclass, field
from typing import Any

from app.ai.llm import LLMError


@dataclass
class FakeProvider:
    reply: dict[str, Any] | Exception
    name: str = "fake"
    personal_data_ok: bool = True
    calls: list[tuple[str, str]] = field(default_factory=list)

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        self.calls.append((system, user))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def failing(name: str = "down", personal_data_ok: bool = True) -> FakeProvider:
    return FakeProvider(reply=LLMError("down"), name=name, personal_data_ok=personal_data_ok)
