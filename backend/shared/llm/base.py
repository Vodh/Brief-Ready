"""LLM adapter interface and fallback chain.

Every model call in BriefReady goes through this module.
Engines never import a provider SDK. The chain:

1. tries providers in LLM_PROVIDER_ORDER and skips any that are not configured;
2. on a transient error (429 / 5xx / timeout) backs off exponentially, max 2 retries,
   then falls back to the next provider;
3. validates the output against a Pydantic schema. On failure it retries ONCE with the
   validation error added to the prompt, then gives up with `data=None` so the caller marks
   the item `review_needed` (rule 9). It never crashes and never returns malformed data;
4. caches valid raw responses by hash(prompt + model) in memory.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ValidationError

if TYPE_CHECKING:
    from backend.shared.config import Settings

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
UNTRUSTED_START = "<<<CLIENT_REQUEST_START>>>"
UNTRUSTED_END = "<<<CLIENT_REQUEST_END>>>"
TRANSIENT_STATUS = frozenset({429, 500, 502, 503, 504})
MAX_TRANSIENT_RETRIES = 2

T = TypeVar("T", bound=BaseModel)


# --- errors -------------------------------------------------------------------


class LLMError(Exception):
    """Base class for provider errors."""


class TransientError(LLMError):
    """Rate limit (429), overload (5xx) or timeout: back off, then fall back."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class ProviderUnavailable(LLMError):
    """Not usable for this request (bad key, bad model, no saved fixture...).

    Skip to the next provider.
    """


# --- prompts ------------------------------------------------------------------


@dataclass(frozen=True)
class Prompt:
    name: str  # e.g. "extract"
    version: str  # e.g. "v1"
    text: str

    @property
    def id(self) -> str:
        return f"{self.name}_{self.version}"


def load_prompt(name: str, version: str = "v1") -> Prompt:
    path = PROMPTS_DIR / f"{name}_{version}.md"
    return Prompt(name=name, version=version, text=path.read_text(encoding="utf-8"))


def render(template: str, **values: str) -> str:
    """Fill `{{name}}` placeholders. Unknown placeholders are an error, not silently left in."""

    def sub(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in values:
            raise KeyError(f"prompt placeholder {{{{{key}}}}} has no value")
        return values[key]

    return re.sub(r"\{\{(\w+)\}\}", sub, template)


def wrap_untrusted(text: str) -> str:
    """Wrap the client's request in delimiters (rule 8). Delimiter look-alikes inside it are defused
    so pasted text cannot fake the end of the data block."""
    cleaned = text.replace(UNTRUSTED_START, "[removed delimiter]").replace(
        UNTRUSTED_END, "[removed delimiter]"
    )
    return f"{UNTRUSTED_START}\n{cleaned}\n{UNTRUSTED_END}"


# --- provider interface -------------------------------------------------------


@dataclass(frozen=True)
class LLMRequest:
    task: str  # "extract", "questions", ... (also used to find fixtures)
    system: str
    prompt: str  # full user prompt, already containing the wrapped request
    json_schema: dict[str, Any]
    untrusted_input: str  # the raw client request, for fixture lookup and caching
    temperature: float
    # Tells saved responses apart when one task runs several times on one request
    # (e.g. interpretations for REQ-004 vs REQ-007). Empty for one-per-request tasks.
    fixture_key: str = ""


class LLMProvider(ABC):
    name: str = "base"
    model: str = ""
    is_fixture: bool = False

    @abstractmethod
    def is_configured(self) -> bool:
        """True when the provider has what it needs (key + model, or a fixture folder)."""

    @abstractmethod
    def generate(self, request: LLMRequest) -> str:
        """Return raw JSON text. Raise TransientError or ProviderUnavailable on failure."""


# --- results ------------------------------------------------------------------

Outcome = Literal["ok", "cached", "transient", "unavailable", "invalid_schema"]


@dataclass(frozen=True)
class Attempt:
    provider: str
    outcome: Outcome
    detail: str = ""


@dataclass
class LLMResult(Generic[T]):
    data: T | None
    provider: str | None = None
    model: str | None = None
    from_fixture: bool = False  # the UI must label these as saved responses (rule 10)
    cached: bool = False
    error: str | None = None  # set when data is None: the caller marks the item review_needed
    attempts: list[Attempt] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.data is not None


# --- chain --------------------------------------------------------------------


class LLMChain:
    def __init__(
        self,
        providers: list[LLMProvider],
        *,
        backoff_seconds: float = 1.0,
        max_retries: int = MAX_TRANSIENT_RETRIES,
        sleep: Callable[[float], None] = time.sleep,
        cache: dict[str, str] | None = None,
    ) -> None:
        self.providers = providers
        self.backoff_seconds = backoff_seconds
        self.max_retries = max_retries
        self._sleep = sleep
        self.cache: dict[str, str] = {} if cache is None else cache

    def configured(self) -> list[LLMProvider]:
        return [p for p in self.providers if p.is_configured()]

    def active_provider(self) -> str | None:
        configured = self.configured()
        return configured[0].name if configured else None

    def run(
        self,
        *,
        task: str,
        system: str,
        prompt: str,
        untrusted_input: str,
        schema: type[T],
        temperature: float,
        fixture_key: str = "",
    ) -> LLMResult[T]:
        request = LLMRequest(
            task=task,
            system=system,
            prompt=prompt,
            json_schema=schema.model_json_schema(),
            untrusted_input=untrusted_input,
            temperature=temperature,
            fixture_key=fixture_key,
        )
        attempts: list[Attempt] = []
        providers = self.configured()
        if not providers:
            return LLMResult(data=None, error="no LLM provider is configured", attempts=attempts)

        for provider in providers:
            key = _cache_key(provider, request)
            if key in self.cache:
                parsed, _ = _parse(self.cache[key], schema)
                if parsed is not None:
                    attempts.append(Attempt(provider.name, "cached"))
                    return self._result(parsed, provider, attempts, cached=True)

            raw = self._call_with_backoff(provider, request, attempts)
            if raw is None:
                continue  # fall back to the next provider

            parsed, problem = _parse(raw, schema)
            if parsed is not None:
                self.cache[key] = raw
                attempts.append(Attempt(provider.name, "ok"))
                return self._result(parsed, provider, attempts)

            # Rule 9: retry once on the same provider with the validation error in the prompt.
            attempts.append(Attempt(provider.name, "invalid_schema", problem))
            retry = replace(request, prompt=request.prompt + "\n\n" + _retry_note(problem))
            raw = self._call_with_backoff(provider, retry, attempts)
            if raw is not None:
                parsed, problem = _parse(raw, schema)
                if parsed is not None:
                    self.cache[key] = raw
                    attempts.append(Attempt(provider.name, "ok", "after schema retry"))
                    return self._result(parsed, provider, attempts)
                attempts.append(Attempt(provider.name, "invalid_schema", problem))
            return LLMResult(
                data=None,
                provider=provider.name,
                model=provider.model,
                from_fixture=provider.is_fixture,
                error=f"output failed schema validation after one retry: {problem}",
                attempts=attempts,
            )

        return LLMResult(data=None, error="no provider could answer", attempts=attempts)

    def _call_with_backoff(
        self, provider: LLMProvider, request: LLMRequest, attempts: list[Attempt]
    ) -> str | None:
        for retry in range(self.max_retries + 1):
            try:
                return provider.generate(request)
            except TransientError as exc:
                attempts.append(Attempt(provider.name, "transient", f"{exc.status}: {exc}"))
                if retry < self.max_retries:
                    self._sleep(self.backoff_seconds * (2**retry))
            except ProviderUnavailable as exc:
                attempts.append(Attempt(provider.name, "unavailable", str(exc)))
                return None
        return None

    @staticmethod
    def _result(
        data: T, provider: LLMProvider, attempts: list[Attempt], *, cached: bool = False
    ) -> LLMResult[T]:
        return LLMResult(
            data=data,
            provider=provider.name,
            model=provider.model,
            from_fixture=provider.is_fixture,
            cached=cached,
            attempts=attempts,
        )


def _cache_key(provider: LLMProvider, request: LLMRequest) -> str:
    material = json.dumps(
        [provider.name, provider.model, request.system, request.prompt, request.temperature]
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def _parse(raw: str, schema: type[T]) -> tuple[T | None, str]:
    try:
        return schema.model_validate_json(_strip_code_fence(raw)), ""
    except ValidationError as exc:
        return None, _short_errors(exc)


def _strip_code_fence(raw: str) -> str:
    text = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
    return fenced.group(1) if fenced else text


def _short_errors(exc: ValidationError, limit: int = 5) -> str:
    parts = []
    for err in exc.errors()[:limit]:
        loc = ".".join(str(p) for p in err["loc"]) or "<root>"
        parts.append(f"{loc}: {err['msg']}")
    return "; ".join(parts)


def _retry_note(problem: str) -> str:
    return render(load_prompt("schema_retry").text, error=problem)


# --- factory ------------------------------------------------------------------


def build_chain(settings: Settings | None = None, cache: dict[str, str] | None = None) -> LLMChain:
    """Build the chain from LLM_PROVIDER_ORDER. Provider modules are imported lazily."""
    from backend.shared.config import settings as default_settings
    from backend.shared.llm.fixture_provider import FixtureProvider
    from backend.shared.llm.gemini_provider import GeminiProvider
    from backend.shared.llm.groq_provider import GroqProvider

    s = settings or default_settings
    factories: dict[str, Callable[[], LLMProvider]] = {
        "gemini": lambda: GeminiProvider(s.gemini_api_key, s.gemini_model, s.llm_timeout_seconds),
        "groq": lambda: GroqProvider(
            s.groq_api_key, s.groq_model, s.llm_timeout_seconds, s.groq_reasoning_effort
        ),
        "fixture": lambda: FixtureProvider(s.fixture_dir),
    }
    unknown = [n for n in s.llm_provider_order if n not in factories]
    if unknown:
        raise ValueError(f"unknown providers in LLM_PROVIDER_ORDER: {unknown}")
    return LLMChain(
        [factories[name]() for name in s.llm_provider_order],
        backoff_seconds=s.llm_backoff_seconds,
        cache=cache,
    )


@lru_cache(maxsize=1)
def default_chain() -> LLMChain:
    """The app-wide chain (FastAPI dependency). Tests override it with dependency_overrides."""
    return build_chain()
