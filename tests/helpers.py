"""Shared test helpers: a scripted LLM provider and paths to fixtures."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.shared.llm.base import LLMChain, LLMProvider, LLMRequest, ProviderUnavailable
from backend.shared.llm.fixture_provider import FixtureProvider

TESTS = Path(__file__).resolve().parent
REQUESTS = TESTS / "mock_data" / "requests"
LLM_RESPONSES = TESTS / "mock_data" / "llm_responses"
SAMPLE_TEXT = (REQUESTS / "sample_bakery.txt").read_text(encoding="utf-8")

Reply = dict[str, Any] | str | Exception | Callable[[LLMRequest], Any]


class ScriptedProvider(LLMProvider):
    """Answers by task name. A list of replies is consumed in order (for retries)."""

    name = "scripted"
    model = "scripted-model"

    def __init__(self, script: dict[str, Reply | list[Reply]]) -> None:
        self.script = {k: (list(v) if isinstance(v, list) else [v]) for k, v in script.items()}
        self.calls: list[LLMRequest] = []

    def is_configured(self) -> bool:
        return True

    def generate(self, request: LLMRequest) -> str:
        self.calls.append(request)
        replies = self.script.get(request.task)
        if not replies:
            raise ProviderUnavailable(f"no scripted reply for {request.task}")
        reply = replies.pop(0) if len(replies) > 1 else replies[0]
        if isinstance(reply, Exception):
            raise reply
        if callable(reply):
            reply = reply(request)
        return reply if isinstance(reply, str) else json.dumps(reply)

    def tasks(self) -> list[str]:
        return [c.task for c in self.calls]


def scripted_chain(script: dict[str, Reply | list[Reply]]) -> tuple[LLMChain, ScriptedProvider]:
    provider = ScriptedProvider(script)
    return LLMChain([provider], backoff_seconds=0, sleep=lambda _: None), provider


def fixture_chain() -> LLMChain:
    return LLMChain([FixtureProvider(LLM_RESPONSES)], backoff_seconds=0, sleep=lambda _: None)


def cand(**overrides: Any) -> dict[str, Any]:
    """A candidate requirement as the LLM would return it."""
    data: dict[str, Any] = {
        "text": "Build a website",
        "quote": "website",
        "category": "deliverable",
        "proposed_status": "confirmed",
        "decision_area": "deliverables",
        "open_detail": None,
    }
    data.update(overrides)
    return data
